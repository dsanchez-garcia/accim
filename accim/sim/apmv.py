# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""
Contains the functions to apply setpoints based on the predicted mean vote (PMV) of Fanger and on indices derived
from it: the adaptive PMV (aPMV), with :func:`apply_apmv_setpoints`, the PMV with the expectancy factor (ePMV), with
:func:`apply_epmv_setpoints`, and the PMV, with :func:`apply_pmv_setpoints`.
Unified version supporting EnergyPlus versions pre and post 23.1.

These functions call :func:`accim.sim.pmv_index.apply_pmv_index_setpoints`, which identifies the target zones or
spaces from the Global Model Hierarchy (Space > ZoneList > Zone) and generates the EnergyManagementSystem (EMS) objects
that control thermal comfort dynamically. This module also has the functions that prepare the models for these
setpoints (:func:`add_vrf_system`, :func:`set_pmv_input_parameters`...).

The models are fully air-conditioned, with the windows under the control of the model, unless ``mixed_mode=True`` is
given to the functions of the setpoints: then the EMS opens and closes the windows of the occupied zones, with neither
heating nor cooling while they are open (:mod:`accim.sim.pmv_mixed_mode`).
"""

import hashlib
import math
import numbers
import os
import warnings
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd

from accim._deprecation import accepts_legacy_kwargs
from accim._stack_level import find_stack_level
from accim.sim.pmv_index import (_resolve_targets, apply_pmv_index_setpoints, arguments_table,
                                 both_adaptive_coefficients, get_adaptive_coefficients, metabolic_correction_names,
                                 resolve_adaptive_coefficients)
from accim.sim.pmv_mixed_mode import DEFAULTS as _MIXED_MODE
from accim.sim.pmv_mixed_mode import _model_name
from accim.sim.targets import sanitize_ems_name
from accim.utils.editing import transform_ddmm_to_int
from accim.utils.people import get_people_definition, get_people_objects, is_people_instance

__all__ = [
    'CLOTHING_OUTDOOR_METRICS',
    'add_ems_debug_output',
    'add_vrf_system',
    'apply_apmv_setpoints',
    'apply_epmv_setpoints',
    'apply_pmv_setpoints',
    'change_adaptive_coeff',
    'clothing_insulation_values',
    'generate_df_from_args',
    'get_adaptive_coefficients',
    'get_available_target_names',
    'get_input_template_dictionary',
    'set_pmv_input_parameters',
    'set_zones_always_occupied',
]

#: The eppy or besos IDF object of a model
IDF = Any
_sanitize_ems_name = sanitize_ems_name

#: The names of the arguments in accim 0.x -> their names since accim 1.0.0 (the old names keep working, with a
#: DeprecationWarning). The EMS variables keep the old names (adap_coeff_cooling_<target>...).
_LEGACY_ARGUMENTS = {
    'outputs_freq': 'output_frequencies',
    'other_PMV_related_outputs': 'other_pmv_related_outputs',
    'adap_coeff_cooling': 'adaptive_coefficient_cooling',
    'adap_coeff_heating': 'adaptive_coefficient_heating',
    'pmv_cooling_sp': 'pmv_cooling_setpoint',
    'pmv_heating_sp': 'pmv_heating_setpoint',
    'tolerance_cooling_sp_cooling_season': 'cooling_setpoint_tolerance_cooling_season',
    'tolerance_cooling_sp_heating_season': 'cooling_setpoint_tolerance_heating_season',
    'tolerance_heating_sp_cooling_season': 'heating_setpoint_tolerance_cooling_season',
    'tolerance_heating_sp_heating_season': 'heating_setpoint_tolerance_heating_season',
    'dflt_for_adap_coeff_cooling': 'default_adaptive_coefficient_cooling',
    'dflt_for_adap_coeff_heating': 'default_adaptive_coefficient_heating',
    'dflt_for_pmv_cooling_sp': 'default_pmv_cooling_setpoint',
    'dflt_for_pmv_heating_sp': 'default_pmv_heating_setpoint',
    'dflt_for_tolerance_cooling_sp_cooling_season': 'default_cooling_setpoint_tolerance_cooling_season',
    'dflt_for_tolerance_cooling_sp_heating_season': 'default_cooling_setpoint_tolerance_heating_season',
    'dflt_for_tolerance_heating_sp_cooling_season': 'default_heating_setpoint_tolerance_cooling_season',
    'dflt_for_tolerance_heating_sp_heating_season': 'default_heating_setpoint_tolerance_heating_season',
    'SupplyAirTempInputMethod': 'supply_air_temp_input_method',
    'VRFschedule': 'vrf_availability_schedule',
    'eer': 'vrf_eer',
    'cop': 'vrf_cop',
    'verbose_mode': 'verbose',
}
#: The arguments of the setpoints (the columns of the DataFrame of generate_df_from_args), accim 0.x -> 1.0.0
_LEGACY_SETPOINT_ARGUMENTS = {old: new for old, new in _LEGACY_ARGUMENTS.items()
                              if old.startswith(('adap_coeff', 'pmv_', 'tolerance_'))}
#: Decorator: the function also accepts the names of its arguments in accim 0.x
_accepts_legacy_arguments = accepts_legacy_kwargs(_LEGACY_ARGUMENTS)

#: The clothing insulation of set_pmv_input_parameters for the dynamic clothing model of ASHRAE 55 (the method
#: DynamicClothingModelASHRAE55 of the field Clothing Insulation Calculation Method of the People objects)
_DYNAMIC_CLOTHING = 'dynamic_ashrae55'
#: The keys of the dictionaries of set_pmv_input_parameters with a value for each season
_SEASONS = ('heating_season', 'cooling_season')
#: The outdoor temperatures of which the clothing insulation of :func:`set_pmv_input_parameters` can be a function
#: (task H6 of the review of accim 1.2.0, A5): the hourly columns of :func:`accim.sim.preview.outdoor_metrics` of the
#: weather file, with its defaults (α = 0.8 and 30 days): the dry-bulb temperature of each hour ('Tout'), the mean,
#: maximum and minimum of the day ('daily_mean', 'daily_max' and 'daily_min'), the running mean of EN 16798-1:2019,
#: formula (B.1) ('RMOT', the default), its approximate formula (B.2) ('RMOT_7day'), the mean of the 30 previous days of
#: ASHRAE 55-2020, 5.4.2.1 ('PMOT_n'), the reference temperature of the Dutch ATG ('Te_ref_nl') and the monthly mean
#: ('monthly_mean')
CLOTHING_OUTDOOR_METRICS = ('Tout', 'daily_mean', 'daily_max', 'daily_min', 'RMOT', 'RMOT_7day', 'PMOT_n', 'Te_ref_nl',
                            'monthly_mean')


# ==============================================================================
# MAIN FUNCTIONS
# ==============================================================================

@_accepts_legacy_arguments
def apply_apmv_setpoints(
        building: IDF,
        output_frequencies: Sequence[str] = ('hourly',),
        other_pmv_related_outputs: bool = True,
        adaptive_coefficient_cooling: Union[float, str, dict] = 0.293,
        adaptive_coefficient_heating: Union[float, str, dict] = -0.293,
        pmv_cooling_setpoint: Union[float, dict] = 0.5,
        pmv_heating_setpoint: Union[float, dict] = -0.5,
        cooling_setpoint_tolerance_cooling_season: Union[float, dict] = -0.1,
        cooling_setpoint_tolerance_heating_season: Union[float, dict] = -0.1,
        heating_setpoint_tolerance_cooling_season: Union[float, dict] = 0.1,
        heating_setpoint_tolerance_heating_season: Union[float, dict] = 0.1,
        cooling_season_start: Union[float, str] = 121,
        cooling_season_end: Union[float, str] = 274,
        default_adaptive_coefficient_cooling: Union[float, str] = 0.4,
        default_adaptive_coefficient_heating: Union[float, str] = -0.4,
        default_pmv_cooling_setpoint: float = 0.5,
        default_pmv_heating_setpoint: float = -0.5,
        default_cooling_setpoint_tolerance_cooling_season: float = -0.1,
        default_cooling_setpoint_tolerance_heating_season: float = -0.1,
        default_heating_setpoint_tolerance_cooling_season: float = 0.1,
        default_heating_setpoint_tolerance_heating_season: float = 0.1,
        verbose: bool = True,
        adaptive_coefficient_by: str = 'season',
        adaptive_coefficients: Optional[str] = None,
        report_ppd_weighted_hours: bool = False,
        mixed_mode: bool = False,
        mixed_mode_control: Union[str, int, dict] = _MIXED_MODE['mixed_mode_control'],
        ventilation_control: Union[int, dict] = _MIXED_MODE['ventilation_control'],
        ventilation_setpoint_offset: Union[float, dict] = _MIXED_MODE['ventilation_setpoint_offset'],
        min_outdoor_temp: Union[float, dict] = _MIXED_MODE['min_outdoor_temp'],
        max_wind_speed: Union[float, dict] = _MIXED_MODE['max_wind_speed'],
        opening_factor_max_temp_diff: Union[float, dict] = _MIXED_MODE['opening_factor_max_temp_diff'],
        opening_factor_min_temp_diff: Union[float, dict] = _MIXED_MODE['opening_factor_min_temp_diff'],
        min_opening_factor: Union[float, dict] = _MIXED_MODE['min_opening_factor'],
) -> IDF:
    """
    Applies setpoints based on the Adaptive Predicted Mean Vote (aPMV) index.

    This function modifies the EnergyPlus IDF model to include an Energy Management System (EMS)
    control logic. It calculates the aPMV in real-time and adjusts the heating and cooling
    setpoints dynamically to maintain thermal comfort within the specified adaptive limits.

    It supports both legacy EnergyPlus versions (Zone-based) and modern versions (Space-based),
    automatically resolving the model hierarchy. It is :func:`accim.sim.pmv_index.apply_pmv_index_setpoints`
    with the index 'apmv'.

    :param building: The BESOS/eppy IDF object to be modified.
    :param output_frequencies: List of reporting frequencies for the output variables (e.g., ['hourly', 'timestep']).
    :param other_pmv_related_outputs: If True, adds additional comfort-related output variables (e.g., Fanger PMV,
        PPD).
    :param adaptive_coefficient_cooling: Adaptive coefficient (lambda) for cooling: that of the cooling season (or of
        warm sensations, PMV >= 0, with ``adaptive_coefficient_by='pmv_sign'``). Can be a single float (applied
        globally), a key of :data:`accim.constants.APMV_ADAPTIVE_COEFFICIENTS` (its ``cooling`` coefficient; see
        :func:`get_adaptive_coefficients`), or a dict {TargetName: Value} whose values are numbers or keys.
    :param adaptive_coefficient_heating: Adaptive coefficient (lambda) for heating: that of the heating season (or of
        cool sensations, PMV < 0, with ``adaptive_coefficient_by='pmv_sign'``). Float, key of the catalogue (its
        ``heating`` coefficient) or Dict {TargetName: Value}. A key sets only its own argument: give it to
        ``adaptive_coefficients`` to use the two coefficients of an entry (a key on one side with the numeric default
        on the other, which has no source, warns). The keys of the grade 'literature' warn.
    :param pmv_cooling_setpoint: Target aPMV setpoint for cooling. Float or Dict. Default is 0.5. The PMV setpoint
        applied to the thermostat is obtained with the inverse aPMV formula, PMV = aPMV/(1 - lambda*aPMV). No PMV has
        an aPMV of 1/lambda or more, so a warning names the zones with such a setpoint: with 100, to leave a zone
        without cooling, give it a coefficient of 0. With ``adaptive_coefficient_by='pmv_sign'``, it must be >= 0 (a
        ``ValueError`` otherwise).
    :param pmv_heating_setpoint: Target aPMV setpoint for heating. Float or Dict. Default is -0.5. Converted to PMV in
        the same way, and above 1/lambda, with a lambda below 0. With ``adaptive_coefficient_by='pmv_sign'``, it must be
        <= 0.
    :param cooling_setpoint_tolerance_cooling_season: Tolerance added to the cooling setpoint in the cooling
        season.
    :param cooling_setpoint_tolerance_heating_season: Tolerance added to the cooling setpoint in the heating
        season.
    :param heating_setpoint_tolerance_cooling_season: Tolerance added to the heating setpoint in the cooling
        season.
    :param heating_setpoint_tolerance_heating_season: Tolerance added to the heating setpoint in the heating
        season.
    :param cooling_season_start: Start day of the cooling season. Can be an integer (Day of Year) or string ('dd/mm').
        Default is 121 (1 May), as cooling_season_start in AddAccis.
    :param cooling_season_end: End day of the cooling season, which is not included in it. Can be an integer
        (Day of Year) or string ('dd/mm'). Default is 274 (1 October), as cooling_season_end in AddAccis.
    :param default_adaptive_coefficient_cooling: Default value for cooling adaptive coefficient if key is missing in
        dict input.
    :param default_adaptive_coefficient_heating: Default value for heating adaptive coefficient if key is missing in
        dict input.
    :param default_pmv_cooling_setpoint: Default value for cooling PMV setpoint if key is missing in dict input.
    :param default_pmv_heating_setpoint: Default value for heating PMV setpoint if key is missing in dict input.
    :param default_cooling_setpoint_tolerance_cooling_season: Default tolerance value if key is missing.
    :param default_cooling_setpoint_tolerance_heating_season: Default tolerance value if key is missing.
    :param default_heating_setpoint_tolerance_cooling_season: Default tolerance value if key is missing.
    :param default_heating_setpoint_tolerance_heating_season: Default tolerance value if key is missing.
    :param verbose: If True, prints detailed progress messages (added objects) and warnings to the console.
    :param adaptive_coefficient_by: How the adaptive coefficient of each timestep is chosen: 'season' (by default,
        that of the cooling or heating season of the calendar) or 'pmv_sign' (that of the side of the scale of the PMV
        of the zone of the previous timestep, the coefficient for cooling with PMV >= 0 and that for heating with
        PMV < 0, as Yao et al. (2009) and GB/T 50785-2012 define them; the heating setpoint is converted with the
        coefficient for heating, and the cooling setpoint with that for cooling).
    :param adaptive_coefficients: A key of :data:`accim.constants.APMV_ADAPTIVE_COEFFICIENTS` whose two coefficients
        are those of cooling and heating (since accim 1.2.0, verdict #3 of its review: the catalogue is made of pairs);
        None (the default) for those of ``adaptive_coefficient_cooling`` and ``adaptive_coefficient_heating``, which
        must then keep their defaults (a ``ValueError`` otherwise). An entry without one of the coefficients raises a
        ``ValueError``.
    :param report_ppd_weighted_hours: True to count the PPD-weighted hours of each zone, Method C of CEN/TR
        16798-2:2019, Annex D, with the setpoints without the tolerances as the range, on the scale of the PMV (the
        output ``PPD Weighted Hours_<zone>``, see :func:`accim.sim.pmv_index.ppd_weighted_hours_lines`); False (the
        default) for none.
    :param mixed_mode: True for mixed mode (since accim 1.2.0, :mod:`accim.sim.pmv_mixed_mode`): the EMS opens and
        closes the windows of the occupied zones, and the thermostat of a zone has no setpoints (neither heating nor
        cooling) while its windows have an opening. The windows of an occupied zone open if its HVAC system neither
        heated nor cooled in the previous timestep, the zone needs an opening to be held at its ventilation setpoint
        (with ``ventilation_control=2``, its index is above it), its index is below its cooling setpoint, the outdoor
        air is cooler than the zone and warmer than ``min_outdoor_temp``, and the wind speed is not above
        ``max_wind_speed``; on the design days they are closed. False (the default) for the models of before: fully
        air-conditioned, with the windows under the control of the model. Each of the arguments below, which are those
        of the mixed mode, is a value for all the zones or a dict {zone: value} whose missing zones take the default of
        the argument.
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
        tolerances) for the ventilation setpoint, above which the windows open; on the scale of the index. Default is
        0: with setpoints of -0.5 and 0.5, the windows open above neutral.
    :param min_outdoor_temp: The outdoor air temperature (°C) at or below which the windows stay closed. The default,
        -50, is no limit.
    :param max_wind_speed: The wind speed (m/s) above which the windows stay closed. The default, 50, is no limit.
    :param opening_factor_max_temp_diff: With ``ventilation_control=2``, the difference between the temperatures of the
        zone and of the outdoor air (K) from which the windows open by ``min_opening_factor``. Default is 6.
    :param opening_factor_min_temp_diff: With ``ventilation_control=2``, the difference (K) up to which the windows
        open fully. Default is 1.
    :param min_opening_factor: With ``ventilation_control=2``, the opening factor of the windows from
        ``opening_factor_max_temp_diff``, between 0 and 1 (1 opens them fully in every case; with 0 they are shut from
        that difference). Default is 0.25.
    :return: The modified BESOS IDF object with EMS controls added.

    The arguments had other names before accim 1.0.0 (outputs_freq, other_PMV_related_outputs, adap_coeff_cooling,
    pmv_cooling_sp, tolerance_cooling_sp_cooling_season, dflt_for_adap_coeff_cooling, verbose_mode...), which keep
    working with a DeprecationWarning (see the migration guide). The EMS variables keep the old names.
    """
    if adaptive_coefficients is not None:
        adaptive_coefficient_cooling, adaptive_coefficient_heating = both_adaptive_coefficients(
            adaptive_coefficients, adaptive_coefficient_cooling, adaptive_coefficient_heating)
    return apply_pmv_index_setpoints(
        building,
        index='apmv',
        index_parameters=dict(
            adaptive_coefficient_cooling=adaptive_coefficient_cooling,
            adaptive_coefficient_heating=adaptive_coefficient_heating,
            default_adaptive_coefficient_cooling=default_adaptive_coefficient_cooling,
            default_adaptive_coefficient_heating=default_adaptive_coefficient_heating,
            adaptive_coefficient_by=adaptive_coefficient_by,
        ),
        output_frequencies=output_frequencies,
        other_pmv_related_outputs=other_pmv_related_outputs,
        pmv_cooling_setpoint=pmv_cooling_setpoint,
        pmv_heating_setpoint=pmv_heating_setpoint,
        cooling_setpoint_tolerance_cooling_season=cooling_setpoint_tolerance_cooling_season,
        cooling_setpoint_tolerance_heating_season=cooling_setpoint_tolerance_heating_season,
        heating_setpoint_tolerance_cooling_season=heating_setpoint_tolerance_cooling_season,
        heating_setpoint_tolerance_heating_season=heating_setpoint_tolerance_heating_season,
        cooling_season_start=cooling_season_start,
        cooling_season_end=cooling_season_end,
        default_pmv_cooling_setpoint=default_pmv_cooling_setpoint,
        default_pmv_heating_setpoint=default_pmv_heating_setpoint,
        default_cooling_setpoint_tolerance_cooling_season=default_cooling_setpoint_tolerance_cooling_season,
        default_cooling_setpoint_tolerance_heating_season=default_cooling_setpoint_tolerance_heating_season,
        default_heating_setpoint_tolerance_cooling_season=default_heating_setpoint_tolerance_cooling_season,
        default_heating_setpoint_tolerance_heating_season=default_heating_setpoint_tolerance_heating_season,
        verbose=verbose,
        report_ppd_weighted_hours=report_ppd_weighted_hours,
        mixed_mode=mixed_mode,
        mixed_mode_control=mixed_mode_control,
        ventilation_control=ventilation_control,
        ventilation_setpoint_offset=ventilation_setpoint_offset,
        min_outdoor_temp=min_outdoor_temp,
        max_wind_speed=max_wind_speed,
        opening_factor_max_temp_diff=opening_factor_max_temp_diff,
        opening_factor_min_temp_diff=opening_factor_min_temp_diff,
        min_opening_factor=min_opening_factor,
    )


def apply_epmv_setpoints(
        building: IDF,
        output_frequencies: Sequence[str] = ('hourly',),
        other_pmv_related_outputs: bool = True,
        expectancy_factor: Union[float, dict] = 0.8,
        pmv_cooling_setpoint: Union[float, dict] = 0.5,
        pmv_heating_setpoint: Union[float, dict] = -0.5,
        apply_to_heating: bool = False,
        metabolic_correction: bool = False,
        cooling_setpoint_tolerance_cooling_season: Union[float, dict] = -0.1,
        cooling_setpoint_tolerance_heating_season: Union[float, dict] = -0.1,
        heating_setpoint_tolerance_cooling_season: Union[float, dict] = 0.1,
        heating_setpoint_tolerance_heating_season: Union[float, dict] = 0.1,
        cooling_season_start: Union[float, str] = 121,
        cooling_season_end: Union[float, str] = 274,
        default_expectancy_factor: float = 0.8,
        default_pmv_cooling_setpoint: float = 0.5,
        default_pmv_heating_setpoint: float = -0.5,
        default_cooling_setpoint_tolerance_cooling_season: float = -0.1,
        default_cooling_setpoint_tolerance_heating_season: float = -0.1,
        default_heating_setpoint_tolerance_cooling_season: float = 0.1,
        default_heating_setpoint_tolerance_heating_season: float = 0.1,
        verbose: bool = True,
        report_ppd_weighted_hours: bool = False,
        mixed_mode: bool = False,
        mixed_mode_control: Union[str, int, dict] = _MIXED_MODE['mixed_mode_control'],
        ventilation_control: Union[int, dict] = _MIXED_MODE['ventilation_control'],
        ventilation_setpoint_offset: Union[float, dict] = _MIXED_MODE['ventilation_setpoint_offset'],
        min_outdoor_temp: Union[float, dict] = _MIXED_MODE['min_outdoor_temp'],
        max_wind_speed: Union[float, dict] = _MIXED_MODE['max_wind_speed'],
        opening_factor_max_temp_diff: Union[float, dict] = _MIXED_MODE['opening_factor_max_temp_diff'],
        opening_factor_min_temp_diff: Union[float, dict] = _MIXED_MODE['opening_factor_min_temp_diff'],
        min_opening_factor: Union[float, dict] = _MIXED_MODE['min_opening_factor'],
) -> IDF:
    """
    Applies setpoints based on the PMV with the expectancy factor (ePMV) of Fanger and Toftum (2002), ePMV = e·PMV,
    which extends the PMV to the buildings without air-conditioning in warm climates, whose occupants feel the warmth
    as less severe than the PMV predicts.

    The expectancy factor e of each zone applies in the cooling season, and only to the warm sensations (the upper
    limit of the comfort zone): the PMV setpoint of the cooling thermostat is ePMV/e, and the heating setpoint is a
    PMV setpoint, as in the heating season, where e is 1. The ePMV of each zone (the output ``ePMV_<zone>``) is e·PMV if
    the PMV is positive, and the PMV otherwise. Fanger and Toftum (2002, Table 1) give e between 0.9 and 1 where
    air-conditioned buildings are common and the warm periods are brief, between 0.7 and 0.9 where some buildings are
    air-conditioned and the summer is warm, and between 0.5 and 0.7 where few buildings are air-conditioned and it is
    warm all the year (:data:`accim.constants.EPMV_EXPECTANCY_RANGES`); e is 1 in air-conditioned buildings. It is
    :func:`accim.sim.pmv_index.apply_pmv_index_setpoints` with the index 'epmv'.

    :param building: The eppy or besos IDF object to be modified.
    :param output_frequencies: The reporting frequencies of the outputs (e.g., ['hourly', 'timestep']).
    :param other_pmv_related_outputs: If True, adds other outputs of the comfort of the zones (Fanger PMV and PPD,
        operative and air temperatures).
    :param expectancy_factor: The expectancy factor e, between 0.5 and 1: one number, or a dict {zone: number} (see
        :func:`get_available_target_names`). Default is 0.8.
    :param pmv_cooling_setpoint: The ePMV setpoint for cooling. Number or dict. Default is 0.5.
    :param pmv_heating_setpoint: The ePMV setpoint for heating, which is a PMV setpoint unless ``apply_to_heating``.
        Number or dict. Default is -0.5.
    :param apply_to_heating: If True, the expectancy factor also applies to the cool sensations (the heating setpoint
        is ePMV/e in the cooling season, and the ePMV of each zone is always e·PMV); Fanger and Toftum (2002) do not
        apply it to them, so a warning is issued.
    :param metabolic_correction: If True, the activity level of the occupants is reduced in the cooling season by
        6.7 % for each unit of PMV above neutral, up to 3 (:data:`accim.constants.EPMV_MET_REDUCTION_PER_PMV`), as
        Fanger and Toftum (2002) do because the occupants slow down in the warmth. EnergyPlus calculates the PMV once
        per timestep, with the activity level of the People objects, so the correction uses the PMV of the previous
        timestep, which is calculated with the corrected activity level: the corrected activity level tends to the one
        whose PMV gives it, a slightly smaller reduction than that of Fanger and Toftum, whose PMV is calculated with
        the activity level without the correction. The activity level also gives the heat gains of the occupants, which
        the correction reduces too (from the next timestep, since EnergyPlus calculates the internal gains before the
        EMS programs of the setpoints run). The activity level schedule of each People object becomes a copy of it
        that the EMS sets, and the outputs ``Metabolic Correction Factor_<people>`` and
        ``Corrected Activity Level_<people>`` report it (see :func:`accim.sim.pmv_index.metabolic_correction_names`);
        a People object that applies to several zones has one activity level, reduced with the mean PMV of its
        occupants in them. Set the activity level with :func:`set_pmv_input_parameters` before applying the
        setpoints. Default is False.
    :param cooling_setpoint_tolerance_cooling_season: The tolerance added to the cooling setpoint in the cooling
        season (and the other tolerances, to the other setpoints and seasons), on the ePMV scale. Number or dict.
    :param cooling_season_start: The first day of the cooling season: the day of the year or 'dd/mm'. Default is 121
        (1 May), as in AddAccis.
    :param cooling_season_end: The day after the last day of the cooling season: the day of the year or 'dd/mm'.
        Default is 274 (1 October).
    :param default_expectancy_factor: The expectancy factor of the zones missing in the dict of ``expectancy_factor``
        (and the other ``default_*`` arguments, for the other arguments).
    :param verbose: If True, prints the objects that are added. The warnings are always issued.
    :param report_ppd_weighted_hours: True to count the PPD-weighted hours of each zone, Method C of CEN/TR
        16798-2:2019, Annex D, with the setpoints without the tolerances as the range, on the scale of the PMV (the
        output ``PPD Weighted Hours_<zone>``, see :func:`accim.sim.pmv_index.ppd_weighted_hours_lines`); False (the
        default) for none.
    :param mixed_mode: True for mixed mode (since accim 1.2.0, :mod:`accim.sim.pmv_mixed_mode`): the EMS opens and
        closes the windows of the occupied zones, and the thermostat of a zone has no setpoints (neither heating nor
        cooling) while its windows have an opening. The windows of an occupied zone open if its HVAC system neither
        heated nor cooled in the previous timestep, the zone needs an opening to be held at its ventilation setpoint
        (with ``ventilation_control=2``, its index is above it), its index is below its cooling setpoint, the outdoor
        air is cooler than the zone and warmer than ``min_outdoor_temp``, and the wind speed is not above
        ``max_wind_speed``; on the design days they are closed. False (the default) for the models of before: fully
        air-conditioned, with the windows under the control of the model. Each of the arguments below, which are those
        of the mixed mode, is a value for all the zones or a dict {zone: value} whose missing zones take the default of
        the argument.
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
        tolerances) for the ventilation setpoint, above which the windows open; on the scale of the index. Default is
        0: with setpoints of -0.5 and 0.5, the windows open above neutral.
    :param min_outdoor_temp: The outdoor air temperature (°C) at or below which the windows stay closed. The default,
        -50, is no limit.
    :param max_wind_speed: The wind speed (m/s) above which the windows stay closed. The default, 50, is no limit.
    :param opening_factor_max_temp_diff: With ``ventilation_control=2``, the difference between the temperatures of the
        zone and of the outdoor air (K) from which the windows open by ``min_opening_factor``. Default is 6.
    :param opening_factor_min_temp_diff: With ``ventilation_control=2``, the difference (K) up to which the windows
        open fully. Default is 1.
    :param min_opening_factor: With ``ventilation_control=2``, the opening factor of the windows from
        ``opening_factor_max_temp_diff``, between 0 and 1 (1 opens them fully in every case; with 0 they are shut from
        that difference). Default is 0.25.
    :return: The modified IDF object.
    :raises ValueError: If an expectancy factor is not between 0.5 and 1.
    """
    return apply_pmv_index_setpoints(
        building,
        index='epmv',
        index_parameters=dict(
            expectancy_factor=expectancy_factor,
            default_expectancy_factor=default_expectancy_factor,
            apply_to_heating=apply_to_heating,
            metabolic_correction=metabolic_correction,
        ),
        output_frequencies=output_frequencies,
        other_pmv_related_outputs=other_pmv_related_outputs,
        pmv_cooling_setpoint=pmv_cooling_setpoint,
        pmv_heating_setpoint=pmv_heating_setpoint,
        cooling_setpoint_tolerance_cooling_season=cooling_setpoint_tolerance_cooling_season,
        cooling_setpoint_tolerance_heating_season=cooling_setpoint_tolerance_heating_season,
        heating_setpoint_tolerance_cooling_season=heating_setpoint_tolerance_cooling_season,
        heating_setpoint_tolerance_heating_season=heating_setpoint_tolerance_heating_season,
        cooling_season_start=cooling_season_start,
        cooling_season_end=cooling_season_end,
        default_pmv_cooling_setpoint=default_pmv_cooling_setpoint,
        default_pmv_heating_setpoint=default_pmv_heating_setpoint,
        default_cooling_setpoint_tolerance_cooling_season=default_cooling_setpoint_tolerance_cooling_season,
        default_cooling_setpoint_tolerance_heating_season=default_cooling_setpoint_tolerance_heating_season,
        default_heating_setpoint_tolerance_cooling_season=default_heating_setpoint_tolerance_cooling_season,
        default_heating_setpoint_tolerance_heating_season=default_heating_setpoint_tolerance_heating_season,
        verbose=verbose,
        report_ppd_weighted_hours=report_ppd_weighted_hours,
        mixed_mode=mixed_mode,
        mixed_mode_control=mixed_mode_control,
        ventilation_control=ventilation_control,
        ventilation_setpoint_offset=ventilation_setpoint_offset,
        min_outdoor_temp=min_outdoor_temp,
        max_wind_speed=max_wind_speed,
        opening_factor_max_temp_diff=opening_factor_max_temp_diff,
        opening_factor_min_temp_diff=opening_factor_min_temp_diff,
        min_opening_factor=min_opening_factor,
    )


def apply_pmv_setpoints(
        building: IDF,
        output_frequencies: Sequence[str] = ('hourly',),
        other_pmv_related_outputs: bool = True,
        pmv_cooling_setpoint: Union[float, dict] = 0.5,
        pmv_heating_setpoint: Union[float, dict] = -0.5,
        cooling_setpoint_tolerance_cooling_season: Union[float, dict] = -0.1,
        cooling_setpoint_tolerance_heating_season: Union[float, dict] = -0.1,
        heating_setpoint_tolerance_cooling_season: Union[float, dict] = 0.1,
        heating_setpoint_tolerance_heating_season: Union[float, dict] = 0.1,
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
        mixed_mode_control: Union[str, int, dict] = _MIXED_MODE['mixed_mode_control'],
        ventilation_control: Union[int, dict] = _MIXED_MODE['ventilation_control'],
        ventilation_setpoint_offset: Union[float, dict] = _MIXED_MODE['ventilation_setpoint_offset'],
        min_outdoor_temp: Union[float, dict] = _MIXED_MODE['min_outdoor_temp'],
        max_wind_speed: Union[float, dict] = _MIXED_MODE['max_wind_speed'],
        opening_factor_max_temp_diff: Union[float, dict] = _MIXED_MODE['opening_factor_max_temp_diff'],
        opening_factor_min_temp_diff: Union[float, dict] = _MIXED_MODE['opening_factor_min_temp_diff'],
        min_opening_factor: Union[float, dict] = _MIXED_MODE['min_opening_factor'],
) -> IDF:
    """
    Applies setpoints based on the predicted mean vote (PMV) of Fanger, for instance those of the categories of
    ISO 7730 and EN 16798-1 (-0.2 and 0.2, -0.5 and 0.5, -0.7 and 0.7).

    The thermal comfort thermostats keep the PMV of each occupied zone between the heating and cooling setpoints (with
    their tolerances), as :func:`apply_apmv_setpoints` with adaptive coefficients of 0 does, with the EMS objects of
    the PMV: the programs ``apply_PMV_<zone>`` and ``count_PMV_comfort_hours_<zone>``, the setpoints
    ``PMV_H_SP_<zone>`` and ``PMV_C_SP_<zone>``, and the outputs ``PMV_<zone>``, ``PMV Heating Setpoint_<zone>``...
    It is :func:`accim.sim.pmv_index.apply_pmv_index_setpoints` with the index 'pmv'.

    :param building: The eppy or besos IDF object to be modified.
    :param output_frequencies: The reporting frequencies of the outputs (e.g., ['hourly', 'timestep']).
    :param other_pmv_related_outputs: If True, adds other outputs of the comfort of the zones (Fanger PMV and PPD,
        operative and air temperatures).
    :param pmv_cooling_setpoint: The PMV setpoint for cooling: one number, or a dict {zone: number} (see
        :func:`get_available_target_names`).
    :param pmv_heating_setpoint: The PMV setpoint for heating. Number or dict.
    :param cooling_setpoint_tolerance_cooling_season: The tolerance added to the cooling setpoint in the cooling
        season (and the other tolerances, to the other setpoints and seasons). Number or dict.
    :param cooling_season_start: The first day of the cooling season: the day of the year or 'dd/mm'. Default is 121
        (1 May), as in AddAccis.
    :param cooling_season_end: The day after the last day of the cooling season: the day of the year or 'dd/mm'.
        Default is 274 (1 October).
    :param default_pmv_cooling_setpoint: The cooling setpoint of the zones missing in the dict of
        ``pmv_cooling_setpoint`` (and the other ``default_*`` arguments, for the other arguments).
    :param verbose: If True, prints the objects that are added. The warnings are always issued.
    :param report_ppd_weighted_hours: True to count the PPD-weighted hours of each zone, Method C of CEN/TR
        16798-2:2019, Annex D, with the setpoints without the tolerances as the range, on the scale of the PMV (the
        output ``PPD Weighted Hours_<zone>``, see :func:`accim.sim.pmv_index.ppd_weighted_hours_lines`); False (the
        default) for none.
    :param mixed_mode: True for mixed mode (since accim 1.2.0, :mod:`accim.sim.pmv_mixed_mode`): the EMS opens and
        closes the windows of the occupied zones, and the thermostat of a zone has no setpoints (neither heating nor
        cooling) while its windows have an opening. The windows of an occupied zone open if its HVAC system neither
        heated nor cooled in the previous timestep, the zone needs an opening to be held at its ventilation setpoint
        (with ``ventilation_control=2``, its index is above it), its index is below its cooling setpoint, the outdoor
        air is cooler than the zone and warmer than ``min_outdoor_temp``, and the wind speed is not above
        ``max_wind_speed``; on the design days they are closed. False (the default) for the models of before: fully
        air-conditioned, with the windows under the control of the model. Each of the arguments below, which are those
        of the mixed mode, is a value for all the zones or a dict {zone: value} whose missing zones take the default of
        the argument.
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
        tolerances) for the ventilation setpoint, above which the windows open; on the scale of the index. Default is
        0: with setpoints of -0.5 and 0.5, the windows open above neutral.
    :param min_outdoor_temp: The outdoor air temperature (°C) at or below which the windows stay closed. The default,
        -50, is no limit.
    :param max_wind_speed: The wind speed (m/s) above which the windows stay closed. The default, 50, is no limit.
    :param opening_factor_max_temp_diff: With ``ventilation_control=2``, the difference between the temperatures of the
        zone and of the outdoor air (K) from which the windows open by ``min_opening_factor``. Default is 6.
    :param opening_factor_min_temp_diff: With ``ventilation_control=2``, the difference (K) up to which the windows
        open fully. Default is 1.
    :param min_opening_factor: With ``ventilation_control=2``, the opening factor of the windows from
        ``opening_factor_max_temp_diff``, between 0 and 1 (1 opens them fully in every case; with 0 they are shut from
        that difference). Default is 0.25.
    :return: The modified IDF object.
    """
    return apply_pmv_index_setpoints(
        building,
        index='pmv',
        output_frequencies=output_frequencies,
        other_pmv_related_outputs=other_pmv_related_outputs,
        pmv_cooling_setpoint=pmv_cooling_setpoint,
        pmv_heating_setpoint=pmv_heating_setpoint,
        cooling_setpoint_tolerance_cooling_season=cooling_setpoint_tolerance_cooling_season,
        cooling_setpoint_tolerance_heating_season=cooling_setpoint_tolerance_heating_season,
        heating_setpoint_tolerance_cooling_season=heating_setpoint_tolerance_cooling_season,
        heating_setpoint_tolerance_heating_season=heating_setpoint_tolerance_heating_season,
        cooling_season_start=cooling_season_start,
        cooling_season_end=cooling_season_end,
        default_pmv_cooling_setpoint=default_pmv_cooling_setpoint,
        default_pmv_heating_setpoint=default_pmv_heating_setpoint,
        default_cooling_setpoint_tolerance_cooling_season=default_cooling_setpoint_tolerance_cooling_season,
        default_cooling_setpoint_tolerance_heating_season=default_cooling_setpoint_tolerance_heating_season,
        default_heating_setpoint_tolerance_cooling_season=default_heating_setpoint_tolerance_cooling_season,
        default_heating_setpoint_tolerance_heating_season=default_heating_setpoint_tolerance_heating_season,
        verbose=verbose,
        report_ppd_weighted_hours=report_ppd_weighted_hours,
        mixed_mode=mixed_mode,
        mixed_mode_control=mixed_mode_control,
        ventilation_control=ventilation_control,
        ventilation_setpoint_offset=ventilation_setpoint_offset,
        min_outdoor_temp=min_outdoor_temp,
        max_wind_speed=max_wind_speed,
        opening_factor_max_temp_diff=opening_factor_max_temp_diff,
        opening_factor_min_temp_diff=opening_factor_min_temp_diff,
        min_opening_factor=min_opening_factor,
    )


# ==============================================================================
# UTILS
# ==============================================================================

@_accepts_legacy_arguments
def generate_df_from_args(
        target_keys_input: List[str],
        ems_suffixes: List[str],
        adaptive_coefficient_cooling: Union[float, Dict[str, float]],
        adaptive_coefficient_heating: Union[float, Dict[str, float]],
        pmv_cooling_setpoint: Union[float, Dict[str, float]],
        pmv_heating_setpoint: Union[float, Dict[str, float]],
        cooling_setpoint_tolerance_cooling_season: Union[float, Dict[str, float]],
        cooling_setpoint_tolerance_heating_season: Union[float, Dict[str, float]],
        heating_setpoint_tolerance_cooling_season: Union[float, Dict[str, float]],
        heating_setpoint_tolerance_heating_season: Union[float, Dict[str, float]],
        default_adaptive_coefficient_cooling: float,
        default_adaptive_coefficient_heating: float,
        default_pmv_cooling_setpoint: float,
        default_pmv_heating_setpoint: float,
        default_cooling_setpoint_tolerance_cooling_season: float,
        default_cooling_setpoint_tolerance_heating_season: float,
        default_heating_setpoint_tolerance_cooling_season: float,
        default_heating_setpoint_tolerance_heating_season: float,
) -> pd.DataFrame:
    """
    Maps user input arguments (which can be single floats or dictionaries) to the
    resolved target keys. It creates a pandas DataFrame where each row corresponds
    to a target (Space/Zone) and columns correspond to the simulation parameters.

    :param target_keys_input: List of unique keys identifying the targets (e.g., "Space1 People").
    :param ems_suffixes: List of sanitized suffixes corresponding to the keys (e.g., "Space1_People").
    :param adaptive_coefficient_cooling: Adaptive coefficient for cooling (and adaptive_coefficient_heating, for
        heating): a number, a key of :data:`accim.constants.APMV_ADAPTIVE_COEFFICIENTS` or a dictionary of them (see
        :func:`apply_apmv_setpoints`).
    :param pmv_cooling_setpoint: aPMV setpoint for cooling (and pmv_heating_setpoint, for heating).
    :param cooling_setpoint_tolerance_cooling_season: Tolerance of the cooling setpoint in the cooling season (and
        the other tolerances, for the other setpoints and seasons).
    :param default_adaptive_coefficient_cooling: Default value to use if a specific key is missing in the dictionary
        input of adaptive_coefficient_cooling (and the other default_* arguments, for the other arguments).
    :return: A pandas DataFrame indexed by target keys, containing all parameters (a column for each argument, with
        its name) and the 'underscore_zonename'.
    """
    coefficients = resolve_adaptive_coefficients(dict(
        adaptive_coefficient_cooling=adaptive_coefficient_cooling,
        adaptive_coefficient_heating=adaptive_coefficient_heating,
        default_adaptive_coefficient_cooling=default_adaptive_coefficient_cooling,
        default_adaptive_coefficient_heating=default_adaptive_coefficient_heating,
    ))
    return arguments_table(target_keys_input, ems_suffixes, [
        ('adaptive_coefficient_cooling', coefficients['adaptive_coefficient_cooling'],
         coefficients['default_adaptive_coefficient_cooling']),
        ('adaptive_coefficient_heating', coefficients['adaptive_coefficient_heating'],
         coefficients['default_adaptive_coefficient_heating']),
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
    ])


def get_available_target_names(building: IDF) -> List[str]:
    """
    Identifies and returns a list of valid target names (keys) for the current model.
    These keys are what the user should use in the input dictionaries (e.g., adaptive_coefficient_cooling).

    :param building: The BESOS/eppy IDF object.
    :return: A list of strings representing the valid keys (e.g., ['Space1 People', 'Space2 People']).
    """
    targets = _resolve_targets(building)
    return [t['df_key'] for t in targets]


def get_input_template_dictionary(building: IDF) -> Dict[str, str]:
    """
    Generates a template dictionary with all valid target keys and placeholder values.
    Useful for the user to know exactly which keys to populate.

    :param building: The BESOS/eppy IDF object.
    :return: A dictionary {target_name: "replace-me-with-float-value"}.
    """
    keys = get_available_target_names(building)
    return {key: "replace-me-with-float-value" for key in keys}


@_accepts_legacy_arguments
def set_zones_always_occupied(building: IDF, verbose: bool = True):
    """
    Sets the occupancy schedule of all 'People' objects (and 'People:Instance' objects, in
    EnergyPlus 26.2) to 'On' (always occupied). If the 'On' schedule does not exist, it creates it
    (:func:`accim.sim.hvac.schedules.give_schedule`: with a warning if that of the model is not always 1).

    :param building: The BESOS/eppy IDF object.
    :param verbose: If True, prints success messages. Warnings are always printed.
    """
    from accim.sim.hvac.schedules import give_schedule

    # Create 'On' schedule if missing
    if give_schedule(building, 'On', 'Through: 12/31', 'For: AllDays', 'Until: 24:00,1'):
        if verbose:
            print("Added Schedule: On")
    else:
        warnings.warn("Schedule 'On' already exists. Using existing schedule.", stacklevel=find_stack_level())

    # Apply to all People and People:Instance objects
    for i in get_people_objects(building):
        i.Number_of_People_Schedule_Name = 'On'

    if verbose:
        print("Updated all People objects to use schedule 'On'.")


@_accepts_legacy_arguments
def add_vrf_system(
        building: IDF,
        supply_air_temp_input_method: str = 'supply air temperature',
        vrf_eer: float = 2,
        vrf_cop: float = 2.1,
        vrf_availability_schedule: str = 'On 24/7',
        verbose: bool = True,
):
    """
    Adds a Variable Refrigerant Flow (VRF) system to each occupied zone of the model, controlled by
    thermal comfort (Fanger) thermostats, on which apply_apmv_setpoints can then act. The VRF systems are
    autosized, so the zone, system and plant sizing calculations of the model are enabled, as AddAccis does.
    They replace the zone equipment of the model, which is removed whole: its ideal loads systems, packaged
    terminal units, fans, coils... (:mod:`accim.sim.hvac.zone_systems`).
    The zones are fully air-conditioned, as with the ScriptType 'vrf_ac' of AddAccis: the windows and doors of the
    model keep its control, but are closed on the design days, so that EnergyPlus sizes the VRF systems with them
    closed (see :mod:`accim.sim.ems.design_days`). ``mixed_mode=True`` of the functions of the setpoints
    (:func:`apply_apmv_setpoints`...) then gives the windows to the EMS, which also closes them on the design days
    (:mod:`accim.sim.pmv_mixed_mode`).

    :param building: The BESOS/eppy IDF object. A model of the ACCIS whose zones have ``hvac_off_with_windows_open``
        or ``mixed_mode_control`` 'rule' is a ValueError since 2026-12-26, before anything changes: both act through the
        setpoint temperatures of the ACCIS, which the thermal comfort thermostats of these
        systems do not follow (:mod:`accim.sim.ems.thermal_comfort_zones`). And since 2026-12-28 a model whose zones
        are served by loops (an AirLoopHVAC, or a PlantLoop with their equipment) is a ValueError that names them:
        EnergyPlus would stop with them without their zones. Remove them before, or apply the setpoints based on the
        PMV to the HVAC systems that the model has, without this function. And since 2026-12-29 a model with EMS objects
        of its own whose names it cannot share with those that this function adds is a ValueError that names them, too
        (:mod:`accim.sim.ems.own_names`).
    :param supply_air_temp_input_method: Method for supply air temperature ('supply air temperature' or
        'temperature difference').
    :param vrf_eer: Energy Efficiency Ratio for cooling: a number (a ValueError otherwise, before anything changes).
    :param vrf_cop: Coefficient of Performance for heating: a number, too.
    :param vrf_availability_schedule: Name of the availability schedule for the VRF system: a schedule of the model, or
        'On 24/7' (the default), which accim adds (always 1); another name is a ValueError.
    :param verbose: If True, prints the process.

    The arguments had other names before accim 1.0.0 (SupplyAirTempInputMethod, eer, cop, VRFschedule,
    verbose_mode), which keep working with a DeprecationWarning.
    """
    call = dict(locals())
    from accim.sim.arguments import as_numbers
    from accim.sim.build import check_pmv_setpoints
    from accim.sim.ems.design_days import close_windows_on_design_days
    from accim.sim.ems.own_names import check_own_ems_names
    from accim.sim.hvac import vrf
    from accim.sim.model import AccimModel
    from accim.sim.outputs import enable_sizing_calculations
    from accim.sim.people import set_comfort_models

    vrf_eer, vrf_cop = as_numbers(dict(vrf_eer=vrf_eer, vrf_cop=vrf_cop)).values()
    # A model that got the setpoints without these systems has their thermal comfort thermostats, and these systems
    # would give each zone a second one, with which EnergyPlus stops: said here, before anything changes
    check_pmv_setpoints(building, 'vrf_ac', 'pmv')
    check_own_ems_names(building, lambda model: add_vrf_system(**{**call, 'building': model, 'verbose': False}))
    # The EMS names of the setpoints based on the PMV end with the name of the zone: it can begin with a digit
    # (its name in the messages is that of its file, where it has one, instead of the text of the object)
    model = AccimModel(building, 'vrf_ac', 'pmv', verbose=verbose, name=_model_name(building),
                       ems_names_begin_with_zone=False)
    set_comfort_models(model)
    vrf.add_vrf_system(model, supply_air_temp_input_method, vrf_eer=vrf_eer, vrf_cop=vrf_cop,
                       vrf_availability_schedule=vrf_availability_schedule)
    vrf.add_setpoint_schedules(model)
    enable_sizing_calculations(model)
    close_windows_on_design_days(model)


def change_adaptive_coeff(building: IDF, df_arguments: pd.DataFrame):
    """
    Updates the adaptive coefficients in the existing EMS programs based on a new DataFrame.
    This allows modifying parameters (e.g., for optimization) without regenerating the
    entire EMS structure from scratch.

    :param building: The BESOS/eppy IDF object.
    :param df_arguments: DataFrame containing the new coefficients, indexed by target key (as that of
        :func:`generate_df_from_args`, with the columns adaptive_coefficient_cooling, adaptive_coefficient_heating
        and underscore_zonename; the names of the columns before accim 1.0.0, adap_coeff_cooling and
        adap_coeff_heating, keep working with a DeprecationWarning).
    :raises ValueError: If the model has the changeover of a development version of accim
        (:func:`accim.sim.ems.mixed_mode_control.check_no_changeover`).
    """
    from accim.sim.ems.mixed_mode_control import check_no_changeover

    check_no_changeover(building)
    legacy = {old: new for old, new in _LEGACY_SETPOINT_ARGUMENTS.items()
              if old in df_arguments.columns and new not in df_arguments.columns}
    if legacy:
        warnings.warn(f'The names of the columns {list(legacy)} of df_arguments are deprecated since accim 1.0.0; '
                      f'use {list(legacy.values())} instead.', DeprecationWarning, stacklevel=find_stack_level())
        df_arguments = df_arguments.rename(columns=legacy)
    for i in df_arguments.index:
        zonename = df_arguments.loc[i, 'underscore_zonename']

        # The program of this zone or space, by its whole name: the name of a zone can be part of that of another
        # ('Block1_Zone1' in 'Block1_Zone10'), whose program would be changed instead
        program = [p for p in building.idfobjects['EnergyManagementSystem:Program']
                   if p.Name.lower() == f'set_zone_input_data_{zonename}'.lower()]

        if program:
            # Update the lines corresponding to adaptive coefficients (the EMS variables keep the names of accim 0.x)
            program[0].Program_Line_1 = (f'set adap_coeff_cooling_{zonename} = '
                                         f'{df_arguments.loc[i, "adaptive_coefficient_cooling"]}')
            program[0].Program_Line_2 = (f'set adap_coeff_heating_{zonename} = '
                                         f'{df_arguments.loc[i, "adaptive_coefficient_heating"]}')


@_accepts_legacy_arguments
def add_ems_debug_output(building: IDF, verbose: bool = True):
    """
    Adds an Output:EnergyManagementSystem object to the IDF.

    This object enables verbose reporting in the EnergyPlus output files (specifically
    the .edd file). It is essential for debugging EMS scripts, as it lists all
    available actuators, internal variables, and runtime errors.

    Configuration applied:

    - Actuator Availability: Verbose
    - Internal Variable Availability: Verbose
    - EMS Runtime Language Debug Output Level: Verbose

    :param building: The BESOS/eppy IDF object.
    :param verbose: If True, prints success messages. Warnings are always printed.
    """
    # Check if the object already exists to avoid duplicates
    output_ems_objs = [i for i in building.idfobjects['Output:EnergyManagementSystem']]

    if len(output_ems_objs) == 0:
        building.newidfobject(
            key='Output:EnergyManagementSystem',
            Actuator_Availability_Dictionary_Reporting='Verbose',
            Internal_Variable_Availability_Dictionary_Reporting='Verbose',
            EMS_Runtime_Language_Debug_Output_Level='Verbose'
        )
        if verbose:
            print("Added Output:EnergyManagementSystem object (Verbose Debugging)")
    else:
        # Warn if it already exists, as it might have different settings
        warnings.warn("Output:EnergyManagementSystem object already exists. Skipping creation.",
                      stacklevel=find_stack_level())


def _day_of_year(name: str, value: Union[float, str]) -> int:
    """A day of the cooling season as a day of the year (1 to 366); 'dd/mm' as in the setpoints ('01/05' is 121)."""
    message = f"{name} must be a day of the year (1 to 366) or a date 'dd/mm', not {value!r}."
    try:
        day = transform_ddmm_to_int(value) if isinstance(value, str) else value
    except (ValueError, IndexError):
        raise ValueError(message) from None
    if isinstance(day, bool) or not isinstance(day, numbers.Real) or day != int(day) or not 1 <= day <= 366:
        raise ValueError(message)
    return int(day)


def _seasonal_schedule_fields(heating: Any, cooling: Any, start: int, end: int) -> List[str]:
    """
    The fields of a Schedule:Compact object (after its type limits) with the value of the heating season and that of
    the cooling season, which goes from the day ``start`` to the day before ``end``, also when it goes on into the next
    year (``start > end``), as in the EMS program set_cooling_season of the PMV-based setpoints. The days are converted
    to dates with a year that is not a leap year, as the dates 'dd/mm' of the setpoints.
    """
    if start < end:
        periods = [(start - 1, heating), (end - 1, cooling), (365, heating)]
    else:
        periods = [(end - 1, cooling), (start - 1, heating), (365, cooling)]
    fields = []
    last = 0
    for last_day, value in periods:
        last_day = min(last_day, 365)
        if last_day <= last:
            continue
        day = date(2007, 1, 1) + timedelta(days=last_day - 1)
        fields += [f'Through: {day.month}/{day.day}', 'For: AllDays', f'Until: 24:00,{value}']
        last = last_day
    return fields


def _schedule_tokens(fields: Sequence[Any]) -> List[str]:
    """The fields of a Schedule:Compact object as EnergyPlus reads them: ``'Until: 24:00,0.5'`` is one field in the
    objects that this module writes, and two fields in those that eppy reads from an IDF file."""
    return [token.strip() for token in ','.join(str(field) for field in fields).split(',') if token.strip()]


def _seasonal_schedule_values(building: IDF, name: str, start: int, end: int) -> Optional[Tuple[float, float]]:
    """
    The values of the heating season and of the cooling season of a schedule that :func:`set_pmv_input_parameters`
    writes: a Schedule:Compact object with one value for the year, or with the fields of
    :func:`_seasonal_schedule_fields` for these days of the cooling season. They are found by writing those fields
    again with the values of the object, in both orders, so no date is read (the fields are compared without their
    spaces and capitals). A Schedule:Constant object has its value in both seasons. None if the model has no
    Schedule:Compact or Schedule:Constant object with this name, or it is another schedule (other days, other
    periods of the day or of the week).
    """
    if not name:
        return None
    constant = building.getobject('Schedule:Constant', name)
    if constant is not None:
        try:
            return float(constant.Hourly_Value), float(constant.Hourly_Value)
        except (TypeError, ValueError):
            return None
    schedule = building.getobject('Schedule:Compact', name)
    if schedule is None:
        return None
    tokens = _schedule_tokens(schedule.fieldvalues[3:])
    try:
        values = [float(token) for token in tokens[3::4]]
    except ValueError:
        return None
    if not values or len(tokens) != 4 * len(values):
        return None
    pairs = [(values[0], values[0])] if len(values) == 1 else [(values[0], values[1]), (values[1], values[0])]
    for heating, cooling in pairs:
        written = [_seasonal_schedule_fields(heating, cooling, start, end)]
        if len(values) == 1:
            written.append(['Through: 12/31', 'For: AllDays', f'Until: 24:00,{heating}'])
        for fields in written:
            expected = _schedule_tokens(fields)
            if (len(expected) == len(tokens) and [float(token) for token in expected[3::4]] == values
                    and all(''.join(one.split()).upper() == ''.join(other.split()).upper()
                            for number, (one, other) in enumerate(zip(expected, tokens)) if number % 4 != 3)):
                return heating, cooling
    return None


def _fanger_model_field(target: Any) -> Optional[str]:
    """The field of a People object (or of the People:Definition object of a People:Instance object) that gets the
    Fanger model: its first field Thermal Comfort Model n Type that is empty, so that it keeps the models that it has
    (those of the ACCIS, AdaptiveASH55 and AdaptiveCEN15251, give the running mean outdoor temperatures that its
    sensors read); None if it has the Fanger model already.

    :raises ValueError: If it has not the Fanger model, and all those fields have another one.
    """
    fields = [field for field in (f'Thermal_Comfort_Model_{n}_Type' for n in range(1, 8)) if hasattr(target, field)]
    models = [str(getattr(target, field) or '').strip() for field in fields]
    if 'FANGER' in (model.upper() for model in models):
        return None
    empty = [field for field, model in zip(fields, models) if not model]
    if not empty:
        raise ValueError(f'The {target.key} object "{target.Name}" has no empty field for the thermal comfort model '
                         f"'Fanger', with which EnergyPlus calculates the PMV of its occupants: take one of its models "
                         f'out ({models}).')
    return empty[0]


def _give_fanger_model(target: Any) -> None:
    """Give the Fanger model to a People object, or to a People:Definition object, that has not it
    (:func:`_fanger_model_field`)."""
    field = _fanger_model_field(target)
    if field is not None:
        setattr(target, field, 'Fanger')


def _remove_schedule(building: IDF, name: str) -> None:
    """Remove the schedule with a name, of any type, if the model has one: EnergyPlus stops with two."""
    from accim.sim.hvac.schedules import find_schedule

    _, existing = find_schedule(building, name)
    if existing is not None:
        building.removeidfobject(existing)


def _write_compact_schedule(building: IDF, name: str, fields: List[str]) -> None:
    """Adds a Schedule:Compact object with these fields (after its type limits), replacing the schedule with this name,
    of any type (that of a function of the clothing insulation is a Schedule:File object,
    :func:`_write_clothing_schedule`)."""
    _remove_schedule(building, name)
    building.newidfobject('Schedule:Compact', Name=name, Schedule_Type_Limits_Name='Any Number',
                          **{f'Field_{n}': field for n, field in enumerate(fields, start=1)})


def clothing_insulation_values(function: Callable, epw: Union[str, os.PathLike],
                               outdoor_metric: str = 'RMOT') -> pd.Series:
    """The clothing insulation (clo) of each hour of a weather file, as a function of one of its outdoor temperatures:
    the values that :func:`set_pmv_input_parameters` writes in the Schedule:File object of the clothing insulation of
    the People objects with ``clothing_insulation=function`` (task H6 of the review of accim 1.2.0, A5).

    The function receives a pandas Series with the hourly values of the column ``outdoor_metric`` of
    :func:`accim.sim.preview.outdoor_metrics` of the weather file (with its defaults, α = 0.8 and 30 days), indexed by
    the end of each hour, and returns the clothing insulation of each hour (one value per hour, in the same order), so
    it works on whole series (with numpy, such as ``np.where`` or ``np.clip``, or ``np.vectorize`` for a function of
    one value).

    :param function: The function of the outdoor temperature.
    :param epw: The weather file (EPW) of the simulation.
    :param outdoor_metric: A column of :data:`CLOTHING_OUTDOOR_METRICS`: 'RMOT' (the default, the running mean of
        EN 16798-1:2019, formula B.1, with α = 0.8), 'Tout', 'daily_mean'...
    :return: The clothing insulation of each hour, indexed by the end of the hour.
    :raises ValueError: If the function is not callable, the outdoor metric or the weather file is not valid, or the
        function does not return one number of at least 0 for each hour (warning outside 0 to 2 clo, the range of
        ISO 7730:2025, section 4, :data:`accim.constants.PMV_INPUT_RANGES`, and above 1.5 clo, the limit of
        ASHRAE 55-2020, :data:`accim.constants.ASHRAE55_MAX_CLOTHING_INSULATION`).
    """
    from accim.constants import ASHRAE55_MAX_CLOTHING_INSULATION, PMV_INPUT_RANGES
    from accim.sim.preview import outdoor_metrics

    if not callable(function):
        raise ValueError(f'clothing_insulation must be a function of an outdoor temperature, not {function!r}.')
    if outdoor_metric not in CLOTHING_OUTDOOR_METRICS:
        raise ValueError(f'clothing_outdoor_metric must be one of {list(CLOTHING_OUTDOOR_METRICS)} (the hourly columns '
                         f'of accim.sim.preview.outdoor_metrics), not {outdoor_metric!r}.')
    if epw is None or not os.path.isfile(epw):
        raise ValueError(f'A function of clothing_insulation needs the weather file of the simulation (epw), whose '
                         f'outdoor temperatures it takes, not {epw!r}.')
    temperatures = outdoor_metrics(epw).set_index('datetime')[outdoor_metric]
    name = getattr(function, '__name__', repr(function))
    try:
        values = np.asarray(function(temperatures.copy()), dtype=float)
    except (TypeError, ValueError) as error:
        raise ValueError(f'The function {name} of clothing_insulation could not give the clothing insulation of the '
                         f'hourly values of {outdoor_metric} (a pandas Series): {error}. Write it with numpy '
                         f'(np.where, np.clip...), or vectorise it (np.vectorize).') from error
    if values.shape != (len(temperatures),):
        raise ValueError(f'The function {name} of clothing_insulation must return one value for each of the '
                         f'{len(temperatures)} hours of the weather file, not an array of shape {values.shape}.')
    if not np.isfinite(values).all() or (values < 0).any():
        raise ValueError(f'The clothing insulation of the function {name} must be numbers of at least 0 clo (it has '
                         f'{int((~np.isfinite(values) | (values < 0)).sum())} values that are not).')
    low, high = PMV_INPUT_RANGES['clothing_insulation']
    if values.min() < low or values.max() > high:
        warnings.warn(f'The clothing insulation of the function {name} goes from {values.min():.2f} to '
                      f'{values.max():.2f} clo, outside {low} to {high} clo, the range in which ISO 7730:2025 '
                      f'(section 4) uses the PMV.', stacklevel=find_stack_level())
    elif values.max() > ASHRAE55_MAX_CLOTHING_INSULATION:
        warnings.warn(f'The clothing insulation of the function {name} reaches {values.max():.2f} clo, above '
                      f'{ASHRAE55_MAX_CLOTHING_INSULATION} clo, with which ASHRAE 55-2020 does not use the PMV.',
                      stacklevel=find_stack_level())
    return pd.Series(values, index=temperatures.index, name='clothing_insulation')


def _write_clothing_schedule(building: IDF, name: str, values: pd.Series, epw: Union[str, os.PathLike]) -> Path:
    """Write the hourly clothing insulation of a function as a Schedule:File object of the model
    (:func:`accim.sim.schedule_files.write_schedule_file`), replacing the schedule with its name, of any type: a CSV
    file in the folder of the model, named after the schedule, the weather file and its values (so that the files of
    other values, or of other models in the folder, are not replaced)."""
    from accim.sim.schedule_files import write_schedule_file

    digest = hashlib.sha1(','.join(repr(float(value)) for value in values).encode('utf-8')).hexdigest()[:8]
    return write_schedule_file(building, name, values.to_numpy(), f'{name}_{Path(os.fspath(epw)).stem}_{digest}.csv',
                               epw=epw)


def _people_number(value: Any, name: str, zone: str = '') -> Any:
    """An input of the PMV of the occupants as a number if it is a text with one ('0.5'), as in the other arguments; the
    numbers, None, 'dynamic_ashrae55', the functions and the dictionaries by season, as they are.

    :raises ValueError: If it is something else. Until 2027-01-01 it was written in the schedule, with which EnergyPlus
        stops.
    """
    from accim.sim.arguments import as_numbers

    number = isinstance(value, numbers.Real) and not isinstance(value, bool)
    dynamic = isinstance(value, str) and value.strip().lower() == _DYNAMIC_CLOTHING
    if value is None or number or dynamic or callable(value) or isinstance(value, dict):
        return value
    try:
        return as_numbers({name: value}, zone)[name]
    except ValueError as error:
        text = f" (its only text is '{_DYNAMIC_CLOTHING}')" if name == 'clothing_insulation' else ''
        raise ValueError(f'{str(error)[:-1]}{text}.') from None


def _check_people_input(value: Any, name: str) -> None:
    """Stop with a value of an input of the PMV of the occupants that cannot be (since 2026-12-29): EnergyPlus would
    calculate the PMV with it, or stop. What is not a number is not looked at here.

    :param name: 'activity_level', 'clothing_insulation', 'air_velocity' or 'work_efficiency'.
    """
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        return
    valid, wanted = {'activity_level': (value > 0, 'above 0 W/person'),
                     'work_efficiency': (0 <= value <= 1, 'between 0 and 1')}.get(name, (value >= 0, '0 or more'))
    if not valid or math.isinf(value):
        raise ValueError(f'{name} must be {wanted}, not {value!r}.')


@_accepts_legacy_arguments
def set_pmv_input_parameters(
        building: IDF,
        activity_level: Optional[Union[float, Dict[str, Any]]] = None,
        clothing_insulation: Optional[Union[float, str, Dict[str, Any], Callable]] = None,
        air_velocity: Optional[Union[float, Dict[str, float]]] = None,
        work_efficiency: Optional[Union[float, Dict[str, float]]] = None,
        verbose: bool = True,
        *,
        cooling_season_start: Union[float, str] = 121,
        cooling_season_end: Union[float, str] = 274,
        epw: Optional[Union[str, os.PathLike]] = None,
        clothing_outdoor_metric: str = 'RMOT',
):
    """
    Modifies 'People' objects in the IDF to set the parameters that influence the PMV calculation.

    It writes a 'Schedule:Compact' object for each specified parameter of each People object (Sch_Act_<people>,
    Sch_Clo_<people>, Sch_Vel_<people> and Sch_Eff_<people>), replacing the one of a previous call, and assigns it to
    the People object. In models of EnergyPlus 26.2 with 'People:Instance' objects, the schedules are assigned to the
    People:Instance objects, and the Fanger model is set in the 'People:Definition' objects they reference.

    The People objects that get a schedule also get the Fanger model, if they have not it, in their first field Thermal
    Comfort Model n Type that is empty: the models that they have stay. If all those fields have one, it is an error,
    as with the setpoints based on the PMV (since 2026-12-26; until then the first one was replaced). (Before accim
    1.2.0 the Fanger model replaced their first model always; in a model with the ACCIS that is AdaptiveASH55, whose
    running mean outdoor temperature a sensor of the ACCIS reads, and EnergyPlus stopped with a fatal error.)

    In a model prepared for the setpoints of a hook that reads the inputs of the occupants from the People objects
    (:mod:`accim.sim.comfort_hooks`), the sensors of the hook are those of the schedules that the People objects had
    then: set these inputs before the setpoints, or call :func:`accim.sim.comfort_hooks.update_people_sensors` after
    this function.

    IMPORTANT: If a parameter is set to None (default), it will NOT be modified in the IDF.
    This allows you to update only specific parameters (e.g., just air velocity) without
    overwriting existing schedules for activity or clothing.

    Each parameter takes one value for all the targets, or a dictionary with a value for each target (the names of
    :func:`get_available_target_names`). Since accim 1.2.0, a value of the activity level, of the clothing insulation
    or of the air velocity can also be a dictionary with a value for each season, such as
    ``{'heating_season': 1.0, 'cooling_season': 0.5}``: the schedule has the value of the cooling season from
    ``cooling_season_start`` to the day before ``cooling_season_end``, as the cooling season of the PMV-based setpoints
    (:func:`apply_apmv_setpoints`...), so give them the same days, and that of the heating season the rest of the year.
    A dictionary with one season only, such as ``{'cooling_season': 0.5}``, changes the value of that season and keeps
    that of the other one, which is read from the schedule that the People object has: it must have one value for
    the year (a Schedule:Constant object, or a Schedule:Compact object with one value until the end of the year for
    all the days, as those of this function), or be one that this function wrote with a value for each season and the
    same days of the cooling season (the parameters by season of the parametric module, such as
    ``clothing_insulation_cooling_season``, set their values so).
    The clothing insulation can also be ``'dynamic_ashrae55'``: the dynamic clothing model of ASHRAE 55 (the Clothing
    Insulation Calculation Method DynamicClothingModelASHRAE55 of EnergyPlus), with which EnergyPlus calculates the
    clothing insulation of each day from the outdoor air temperature at 6 a.m., instead of reading the clothing
    insulation schedule. A number or a dictionary by season sets the method ClothingInsulationSchedule, the default of
    EnergyPlus, if the People object had another one.

    Since accim 1.2.0 (task H6 of its review, A5), the clothing insulation can also be a function of an outdoor
    temperature of the weather file of the simulation (``epw``): ``clothing_insulation=function`` gives the clothing
    insulation of each hour of the file from the hourly values of ``clothing_outdoor_metric``
    (:func:`clothing_insulation_values`, 'RMOT' by default, the running mean of EN 16798-1 with α = 0.8, from
    :func:`accim.sim.preview.outdoor_metrics`), written as a Schedule:File object ``Sch_Clo_<people>`` instead of the
    Schedule:Compact object, with a CSV file in the folder of the model (:mod:`accim.sim.schedule_files`: the values of
    the hours of the weather file, in standard time).

    :param building: The BESOS/eppy IDF object.
    :param activity_level: Metabolic rate in W/person, or a dictionary by season. If None, ignores this parameter.
    :param clothing_insulation: Clothing insulation in clo units, a dictionary by season, 'dynamic_ashrae55' or a
        function of an outdoor temperature of ``epw`` (see :func:`clothing_insulation_values`). If None, ignores this
        parameter.
    :param air_velocity: Air velocity in m/s, or a dictionary by season. If None, ignores this parameter.
    :param work_efficiency: Work efficiency (0.0 - 1.0). If None, ignores this parameter.
    :param verbose: If True, prints created schedules to console.
    :param cooling_season_start: The first day of the cooling season of the dictionaries by season: the day of the year
        or 'dd/mm' (121, 1 May, by default, as in the setpoints).
    :param cooling_season_end: The day after the last day of the cooling season of the dictionaries by season: the day
        of the year or 'dd/mm' (274, 1 October, by default, as in the setpoints).
    :param epw: The weather file of the simulation, which a function of the clothing insulation needs.
    :param clothing_outdoor_metric: The outdoor temperature of the functions of the clothing insulation, a column of
        :data:`CLOTHING_OUTDOOR_METRICS` ('RMOT' by default).
    :raises ValueError: If an activity level is given for a People object whose activity level has the metabolic
        correction of :func:`apply_epmv_setpoints`, which reads it from its schedule: set it before applying them.
        Also, if a dictionary by season does not have the keys 'heating_season' and 'cooling_season' only, or has a
        value that is not a number (since 2027-01-01, also a value without seasons that is not one), if a dictionary
        with one season is given for a People object whose schedule is not
        one that this function writes with the same days, if 'dynamic_ashrae55' or a function is given for another
        parameter, if the days of the cooling season are not days of the year or are the same day, if a function of
        the clothing insulation has no weather file or does not give valid values
        (:func:`clothing_insulation_values`), or if a People object that gets a schedule has not the Fanger model nor
        an empty field for it; and, since 2026-12-29, if a value cannot be (an activity level that is not above 0, a
        negative clothing insulation or air velocity, a work efficiency that is not between 0 and 1), or if
        'dynamic_ashrae55' is given to the occupants of a zone with a thermal comfort (Fanger) thermostat, with which
        EnergyPlus stops (:func:`accim.sim.ems.thermal_comfort_zones.check_dynamic_clothing`). The model does not
        change.
    """
    # 0. The cooling season of the values by season
    season_start = _day_of_year('cooling_season_start', cooling_season_start)
    season_end = _day_of_year('cooling_season_end', cooling_season_end)
    if season_start == season_end:
        raise ValueError('cooling_season_start and cooling_season_end must be different days: the cooling season goes '
                         'from the first one to the day before the second one.')

    # 1. Resolve targets to map People objects to Data Keys
    target_data = _resolve_targets(building)
    df_keys = [t['df_key'] for t in target_data]

    def by_season(arg_val):
        # A dictionary by season, instead of a dictionary with a value for each target
        return isinstance(arg_val, dict) and bool(arg_val) and set(arg_val) <= set(_SEASONS)

    def normalize(value, arg_name):
        # A value of the activity level, the clothing insulation or the air velocity for a target: None, a number,
        # 'dynamic_ashrae55' or ('season', heating, cooling), with None for the season that the dictionary has not
        # (that of the schedule of the People object is kept)
        if isinstance(value, dict):
            if not value or not set(value) <= set(_SEASONS):
                raise ValueError(f"A dictionary by season of {arg_name} must have the keys 'heating_season' and "
                                 f"'cooling_season' only (or one of them, to keep the value of the other season), not "
                                 f"{list(value)}.")
            wrong = {season: number for season, number in value.items()
                     if isinstance(number, bool) or not isinstance(number, numbers.Real)}
            if wrong:
                raise ValueError(f'The values of the dictionary by season of {arg_name} must be numbers: {wrong}.')
            return ('season', value.get('heating_season'), value.get('cooling_season'))
        if isinstance(value, str) and value.strip().lower() == _DYNAMIC_CLOTHING:
            if arg_name != 'clothing_insulation':
                raise ValueError(f"'{_DYNAMIC_CLOTHING}' (the dynamic clothing model of ASHRAE 55) is a value of "
                                 f"clothing_insulation, not of {arg_name}.")
            return _DYNAMIC_CLOTHING
        return value

    def check_value(value, name, zone=''):
        # Only the clothing insulation can be a function of an outdoor temperature (task H6 of the review of 1.2.0)
        if callable(value) and name != 'clothing_insulation':
            raise ValueError(f'A function (of an outdoor temperature of the weather file) is a value of '
                             f'clothing_insulation, not of {name}.')
        value = _people_number(value, name, zone)
        for number in (value.values() if isinstance(value, dict) else [value]):
            _check_people_input(number, name)
        return value

    # Helper to map input args (Float, Dict, or None) to a lookup dictionary
    def map_arg_to_lookup(arg_val, arg_name=None, name=None):
        # arg_name: the name of the argument if it takes values by season ('dynamic_ashrae55' for the clothing)
        name = name or arg_name
        data = {}
        if arg_val is None:
            return data  # Empty dict will return None on .get()

        if isinstance(arg_val, dict) and not (arg_name and by_season(arg_val)):
            # Validate keys
            dropped = [k for k in arg_val if k not in df_keys]
            if dropped:
                seasons = f', and the keys of a dictionary by season are {list(_SEASONS)}' if arg_name else ''
                warnings.warn(f'These keys of {name} are not zones of the model, and their values are not used: '
                              f'{dropped}. The names of its zones are {df_keys}{seasons}.',
                              stacklevel=find_stack_level())

            for k in df_keys:
                value = check_value(arg_val.get(k, None), name, k)  # None if key missing in user dict
                data[k] = normalize(value, arg_name) if arg_name and value is not None else value
        else:
            # Apply single value to all targets
            value = check_value(arg_val, name)
            value = normalize(value, arg_name) if arg_name else value
            for k in df_keys:
                data[k] = value
        return data

    val_map_activity = map_arg_to_lookup(activity_level, 'activity_level')
    val_map_clo = map_arg_to_lookup(clothing_insulation, 'clothing_insulation')
    val_map_vel = map_arg_to_lookup(air_velocity, 'air_velocity')
    val_map_eff = map_arg_to_lookup(work_efficiency, name='work_efficiency')
    dynamic = [target['zone_name'] for target in target_data if val_map_clo.get(target['df_key']) == _DYNAMIC_CLOTHING]
    if dynamic:
        from accim.sim.ems.thermal_comfort_zones import check_dynamic_clothing, thermal_comfort_thermostats

        check_dynamic_clothing('this model', dynamic, thermal_comfort_thermostats(building))
    if clothing_outdoor_metric not in CLOTHING_OUTDOOR_METRICS:
        raise ValueError(f'clothing_outdoor_metric must be one of {list(CLOTHING_OUTDOOR_METRICS)} (the hourly columns '
                         f'of accim.sim.preview.outdoor_metrics), not {clothing_outdoor_metric!r}.')
    # The hourly values of the functions of the clothing insulation, before changing the model
    clothing_values: Dict[int, pd.Series] = {}
    for function in val_map_clo.values():
        if callable(function) and id(function) not in clothing_values:
            clothing_values[id(function)] = clothing_insulation_values(function, epw, clothing_outdoor_metric)

    # 2. Map each People object to the keys of the targets of its instances
    people_to_keys: Dict[str, List[str]] = {}
    for t in target_data:
        for people_name in t['people_names']:
            people_to_keys.setdefault(people_name.strip().upper(), []).append(t['df_key'])

    # The metabolic correction of the ePMV sets the activity level schedule of its People objects (a copy of their
    # schedule, which it reads), so a new activity level schedule would remove the correction
    corrected = [str(people.Name) for people in get_people_objects(building)
                 if val_map_activity.get((people_to_keys.get(people.Name.strip().upper()) or [None])[0]) is not None
                 and str(people.Activity_Level_Schedule_Name).strip().upper()
                 == metabolic_correction_names(people.Name)['schedule'].upper()]
    if corrected:
        raise ValueError(f'The activity level of the People objects {corrected} has the metabolic correction of the '
                         f'ePMV setpoints (apply_epmv_setpoints), which reads it from their schedules: set the '
                         f'activity level with set_pmv_input_parameters before applying the setpoints.')

    # A dictionary with one season keeps the value of the other season of the schedule that each People object has,
    # which must be one of this function with the same days: they are read before changing the model
    kept_seasons: Dict[Tuple[str, str], Tuple[float, float]] = {}
    for people in get_people_objects(building):
        people_keys = people_to_keys.get(people.Name.strip().upper(), [])
        for arg_name, val_map, field in (('activity_level', val_map_activity, 'Activity_Level_Schedule_Name'),
                                         ('clothing_insulation', val_map_clo, 'Clothing_Insulation_Schedule_Name'),
                                         ('air_velocity', val_map_vel, 'Air_Velocity_Schedule_Name')):
            value = val_map.get(people_keys[0]) if people_keys else None
            if not (isinstance(value, tuple) and None in value):
                continue
            schedule = str(getattr(people, field, '') or '').strip()
            found = _seasonal_schedule_values(building, schedule, season_start, season_end)
            if found is None:
                given = 'heating_season' if value[2] is None else 'cooling_season'
                raise ValueError(f"A dictionary of {arg_name} with {given!r} only keeps the value of the other season "
                                 f"of the schedule of the People object: that of '{people.Name}' "
                                 f"({schedule or 'none'}) is not one that this function writes, with one value for "
                                 f"the year or with a value for each season and the cooling season from the day "
                                 f"{season_start} to the day before the day {season_end}. Give the values of both "
                                 f"seasons.")
            kept_seasons[(people.Name.strip().upper(), field)] = found

    # The Fanger model that they get needs an empty field, unless they have it: looked at before changing the model
    for people in get_people_objects(building):
        people_keys = people_to_keys.get(people.Name.strip().upper(), [])
        if people_keys and any(val_map.get(people_keys[0]) is not None
                               for val_map in (val_map_activity, val_map_clo, val_map_vel, val_map_eff)):
            target = get_people_definition(building, people) if is_people_instance(people) else people
            if target is not None:
                _fanger_model_field(target)

    # 3. Iterate over People and People:Instance objects
    for people in get_people_objects(building):
        p_name = people.Name

        # --- A. Find the Target Key for this Person ---
        people_keys = people_to_keys.get(p_name.strip().upper(), [])
        if not people_keys:
            # If we can't map the person, we can't apply parameters
            continue

        # A People object has one schedule per parameter, so the value of its first target is used
        target_key = people_keys[0]
        for arg_name, val_map in [('activity_level', val_map_activity), ('clothing_insulation', val_map_clo),
                                  ('air_velocity', val_map_vel), ('work_efficiency', val_map_eff)]:
            if len({val_map.get(k) for k in people_keys}) > 1:
                warnings.warn(f"People object '{p_name}' applies to several targets ({people_keys}) with different "
                              f"values of {arg_name}. It can only have one schedule, so the value of "
                              f"'{target_key}' is used.", stacklevel=find_stack_level())

        # --- B. Retrieve Values ---
        # If the user didn't provide the arg, these will be None
        act_val = val_map_activity.get(target_key)
        clo_val = val_map_clo.get(target_key)
        vel_val = val_map_vel.get(target_key)
        eff_val = val_map_eff.get(target_key)

        # Sanitized name for schedules
        p_name_san = _sanitize_ems_name(p_name)

        # --- C. Apply Changes (Only if value is not None): a schedule with the value of each parameter ---
        parameters = [
            (act_val, 'Act', 'Activity_Level_Schedule_Name', 'Activity', ' W/person'),
            (clo_val, 'Clo', 'Clothing_Insulation_Schedule_Name', 'Clothing', ' clo'),
            (vel_val, 'Vel', 'Air_Velocity_Schedule_Name', 'Air Velocity', ' m/s'),
            (eff_val, 'Eff', 'Work_Efficiency_Schedule_Name', 'Work Efficiency', ''),
        ]
        any_modified = False
        for value, short_name, field, label, unit in parameters:
            if value is None:
                continue
            any_modified = True
            if isinstance(value, str) and value == _DYNAMIC_CLOTHING:
                # EnergyPlus calculates the clothing insulation, and does not read the clothing insulation schedule
                people.Clothing_Insulation_Calculation_Method = 'DynamicClothingModelASHRAE55'
                if verbose:
                    print(f"Set Clothing for '{p_name}': the dynamic clothing model of ASHRAE 55 "
                          f"(DynamicClothingModelASHRAE55)")
                continue
            sch_name = f'Sch_{short_name}_{p_name_san}'
            if callable(value):
                # A function of an outdoor temperature of the weather file: a Schedule:File object (task H6)
                path = _write_clothing_schedule(building, sch_name, clothing_values[id(value)], epw)
                message = (f"Set {label} for '{p_name}': {getattr(value, '__name__', repr(value))} of "
                           f"{clothing_outdoor_metric} of {Path(os.fspath(epw)).name} (Schedule:File, {path.name})")
            else:
                if isinstance(value, tuple):
                    _, heating, cooling = value
                    if heating is None or cooling is None:
                        kept_heating, kept_cooling = kept_seasons[(p_name.strip().upper(), field)]
                        heating = kept_heating if heating is None else heating
                        cooling = kept_cooling if cooling is None else cooling
                    fields = _seasonal_schedule_fields(heating, cooling, season_start, season_end)
                    message = (f"Set {label} for '{p_name}': {heating}{unit} in the heating season and "
                               f"{cooling}{unit} in the cooling season")
                else:
                    fields = ['Through: 12/31', 'For: AllDays', f'Until: 24:00,{value}']
                    message = f"Set {label} for '{p_name}': {value}{unit}"
                _write_compact_schedule(building, sch_name, fields)
            setattr(people, field, sch_name)
            if short_name == 'Clo':
                # The clothing insulation schedule is only read with the method ClothingInsulationSchedule
                method = str(getattr(people, 'Clothing_Insulation_Calculation_Method', '') or '').strip()
                if method and method.lower() != 'clothinginsulationschedule':
                    people.Clothing_Insulation_Calculation_Method = 'ClothingInsulationSchedule'
            if verbose:
                print(message)

        # --- D. Ensure Fanger Model ---
        # Only force Fanger if we actually touched this object
        if any_modified:
            if is_people_instance(people):
                # The thermal comfort models of a People:Instance object are in its People:Definition
                definition = get_people_definition(building, people)
                if definition is None:
                    warnings.warn(f"People:Definition '{people.People_Definition_Name}' of People:Instance "
                                  f"'{p_name}' not found: the Fanger model could not be set.",
                                  stacklevel=find_stack_level())
                else:
                    _give_fanger_model(definition)
            else:
                _give_fanger_model(people)
