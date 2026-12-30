# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""Verification of the simulations of the models of accim: checks of the outputs against the arguments of
the ACCIS, and of the values that the EMS calculates (the indices derived from the PMV, the metabolic correction of
the ePMV and the setpoints of :func:`accim.sim.preview.compute_setpoints`)."""

import os
import re
import warnings
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from accim.utils.accim_args import get_accim_args_flattened
from accim.utils.outputs import _eso_run_period_start, read_csv_outputs, read_eso_using_readvarseso

__all__ = [
    'AccimSimulationVerifier',
    'verify_accim_simulation',
]

#: The units and the frequency after the variable in the columns of the CSV files of EnergyPlus: ' [C](Hourly)'
_UNITS_AND_FREQUENCY = re.compile(r'\s*\[[^\]]*\]\s*(\([A-Za-z]+\))?\s*$')


def _key_and_variable(column: Any) -> Tuple[str, str]:
    """The key and the variable of a column of the outputs, ``'<key>:<variable>'`` (with or without the units and the
    frequency of the CSV files of EnergyPlus after the variable), in upper case.

    The key is all the text before the last ':', as :func:`accim.utils.outputs.read_eso_using_readvarseso` reads it:
    the names of the output variables of EnergyPlus have no ':', and the keys can have them (the zones
    ``Block1:Zone1`` of the models of DesignBuilder, and their coils, surfaces and People objects). A name without
    ':' has no key (``''``)."""
    key, separator, variable = str(column).upper().rpartition(':')
    variable = _UNITS_AND_FREQUENCY.sub('', variable).strip()
    return (key.strip(), variable) if separator else ('', variable)


def _fragment_rank(name: str, fragment: str) -> Optional[int]:
    """How a name contains a fragment (both in upper case): 0, it is the fragment; 1, it has it as whole words
    ('BLOCK1:ZONE1' in 'BLOCK1:ZONE1 VRF INDOOR UNIT DX COOLING COIL', but not in 'BLOCK1:ZONE10'); 2, it has it
    within a longer word or number; None, it does not have it."""
    if fragment not in name:
        return None
    if name == fragment:
        return 0
    # Whole words: no letter or digit right before or after the fragment
    return 1 if re.search(r'(?<![^\W_])' + re.escape(fragment) + r'(?![^\W_])', name) else 2


def _find_column(columns, key_fragment: Any, variable_fragment: Any, keyless: bool = False) -> Optional[Any]:
    """The column of the outputs whose key contains ``key_fragment`` and whose variable contains
    ``variable_fragment`` (not case-sensitive), or None.

    Of several, the one whose key is closest to the fragment (the fragment itself, then with it as whole words, then
    with it within a longer name), then the one whose variable is, then the first one: the outputs of the zone
    ``Block1:Zone1`` are not taken from those of ``Block1:Zone10``. The keys keep their ':' (see
    :func:`_key_and_variable`). With ``keyless``, a column without a key is taken by its variable alone if no column
    with a key has both fragments."""
    wanted_key, wanted_variable = str(key_fragment).upper().strip(), str(variable_fragment).upper().strip()
    best, best_rank = None, None
    for column in columns:
        key, variable = _key_and_variable(column)
        variable_rank = _fragment_rank(variable, wanted_variable)
        if variable_rank is None:
            continue
        if key:
            key_rank = _fragment_rank(key, wanted_key)
        else:
            key_rank = 3 if keyless else None
        if key_rank is None:
            continue
        if best_rank is None or (key_rank, variable_rank) < best_rank:
            best, best_rank = column, (key_rank, variable_rank)
    return best


def verify_accim_simulation(
        eso_file_path: str,
        idf_path: str,
        eplus_install_dir: Optional[str] = None,
        tolerance: float = 0.1,
        epw: Optional[str] = None,
        calculation_tolerance: float = 1e-3,
        setpoints_not_met: bool = False,
) -> pd.DataFrame:
    """
    Reads EnergyPlus simulation output and verifies that the ACCIS EMS scripts
    added by AddAccis are working correctly.

    The function performs six categories of checks:

    **Check 1 – The setpoints while the HVAC systems are on (per zone):**
    The timesteps in which the HVAC system of a zone is on and the zone is beyond its setpoint (``Check1_Cooling``
    and ``Check1_Heating``):

    - It cools (CoolCoil > 0) and Zone Operative Temperature > ACST_Sch + tolerance
    - It heats (HeatCoil > 0) and Zone Operative Temperature < AHST_Sch - tolerance

    They are not mismatches of the EMS: they tell of the HVAC system, whose capacity or response does not hold the
    setpoint. So they are not rows of the result: its attribute ``attrs['setpoints_not_met']`` has them (a table with
    the columns of the result), the summary counts them, and ``setpoints_not_met=True`` adds them to the result, as
    until accim 1.2.0. With the outputs at timestep frequency, or else hourly.

    **Check 2 – The operation of the windows (per window or door, in mixed mode):**
    The opening factor of each window (``Check2_OpeningFactor``) is that of its EMS programs, ``SetMyVOF_<window>``
    and ``SetWindowOperation_<window>``, with the values that they read at the beginning of each timestep: the
    operative temperature of its zone and what its HVAC system cooled and heated (with the existing HVAC systems, the
    load to the setpoints of its thermostat), of the previous timestep; and the outdoor air temperature and the wind
    speed of its zone, its occupants, and the cooling setpoint, the ventilation setpoint and the minimum outdoor
    temperature that the EMS calculates for its zone, of the timestep itself:

    *HVACmode = 0 (full air-conditioning):* the window is closed.

    *HVACmode = 1 (naturally ventilated):* the window is open, with the opening factor of ``SetMyVOF_<window>``, when
    OutT < OpT, OutT > MinOutTemp, WindSpeed <= MaxWindSpeed, and OpT > VST (VentCtrl = 0) or OpT > ACSTnoTol
    (VentCtrl = 1).

    *HVACmode = 2 (mixed mode):* the window is open (fully with VentCtrl 0 or 1; with the opening factor of
    ``SetMyVOF_<window>`` with VentCtrl 2 or 3) when its HVAC system neither cooled nor heated, OpT < ACST,
    WindSpeed <= MaxWindSpeed, OutT > MinOutTemp, OutT < OpT, its zone is occupied and OpT > VST. With VentCtrl 4, the
    automatic opening (:mod:`accim.sim.ems.auto_opening`), the window has the opening that its zone needs, under those
    conditions but the last one, which is in that opening. The check calculates it again in every timestep from the
    heat that has to leave the zone and that which its windows would take away open in full, as the EMS reports them
    (``Automatic Opening Heat to Remove_<zone>`` and ``Automatic Opening Heat Fully Open_<zone>``), and compares it with
    that of the EMS too (``Automatic Opening Factor_<zone>``, ``Check2_AutomaticOpening``). In the zones that their
    existing HVAC systems cannot cool, whose programs are others since 2026-12-29
    (:func:`accim.sim.hvac.existing.zones_without_cooling`), only the heating counts as the HVAC system on, and OpT can
    be above ACST; the check reads in the programs of each model whether they are those, and a note of the summary names
    the zones whose programs are not those of their equipment.

    That is the mode 'default' of ``mixed_mode_control`` (:mod:`accim.sim.ems.mixed_mode_control`). In the zones with
    'rule' (:mod:`accim.sim.ems.window_rule`), the window is open when the check, which takes one timestep after the
    other as the program of the zone, says so: with the conditions of the rule, and what it measures in each opening
    calculated again from the outputs (from the timesteps in which the windows were open). The decision that the EMS
    reports (``Window Decision_<zone>``) is compared too (``Check2_WindowDecision``). Until the first opening of an
    environment, what the warm-up days left of those measurements is not known: the decision of the timesteps that
    depend on it is not checked, and their opening is compared with that of the decision that the EMS reports (since
    2026-12-29; until then it was not compared, and a zone whose windows never opened had no mismatches). With
    VentCtrl 4 the rule has nothing else to measure, and all the timesteps are checked.

    It needs the outputs at timestep frequency, and does not check the first timestep of each environment. The
    outdoor air temperature and the wind speed that the programs read are those of the zone (*Zone Outdoor Air
    Drybulb Temperature* and *Zone Outdoor Air Wind Speed*, at the height of its centroid), which the standard outputs
    lack: ``output_type='detailed'`` adds them. Without them, those of the site are taken and the summary says so: a
    mismatch may then be the difference between them (in the sample model, 0.0016 K, and a wind speed of 49 % of that
    of the site, which matters where the maximum wind speed is reached). Whether the HVAC system of the zone was off
    is what the EMS read of it at the beginning of the timestep (its sensors: the last system timestep of the previous
    timestep), which ``output_type='detailed'`` adds as outputs of the EMS (``Cooling Coil Rate Read by the
    EMS_<zone>``...); without them it is taken from the outputs of the coils of the previous timestep, its means, and
    the summary says so: a window that the EMS opened after a timestep in which a coil worked in a part of it only
    is then reported as a mismatch (939 in a year of the sample model with ventilation control 3). Until accim 1.2.0
    this check compared the conditions with the outputs of the same timestep, and with constants for the ventilation
    setpoint and the minimum outdoor temperature, so it reported timesteps that were not mismatches; and checks 1 and
    2 skipped the zones and the windows whose names have ':' (those of the models of DesignBuilder).

    *Neither heating nor cooling with the windows open*, in the zones with ``hvac_off_with_windows_open``
    (:mod:`accim.sim.ems.hvac_off`) and in those with 'rule', which always have it: in HVAC mode 2, in every timestep
    in which one of their windows has an opening, the schedules of the setpoints of their
    thermostat (``AHST_Sch_<zone>`` and ``ACST_Sch_<zone>``) have -100 and 100 °C (``Check2_NoSetpoints``), and their
    HVAC system neither heats nor cools (``Check2_CoilsOff``): what the EMS read of it at the beginning of the next
    timestep is 0 (the outputs ``... Read by the EMS_<zone>`` of ``output_type='detailed'``) or, without them, the
    outputs that the EMS sensors of its coils read are 0 in the timestep. In the other timesteps, with all of its
    windows closed, those schedules have the setpoints of the comfort standard while the zone is occupied (the outputs
    ``Adaptive Heating Setpoint Temperature_<zone>`` and ``Adaptive Cooling Setpoint Temperature_<zone>``), and -100
    and 100 °C while it is not (``Check2_SetpointsBack``, since 2026-12-26). In a zone with one of them that a thermal
    comfort (Fanger) thermostat controls, which does not follow those schedules, every timestep with a window open in
    which that
    thermostat controls the zone is a mismatch of ``Check2_NoSetpoints`` (since 2026-12-26, when accim began to
    refuse both in such a zone, :mod:`accim.sim.ems.thermal_comfort_zones`; until then the check passed it by the
    values of the schedules). It controls the zone while its control type schedule is not 0: the values of that
    schedule are read if the outputs have them, and without them it is taken to control it in all of them.

    *The mixed mode of the setpoints based on the PMV* (:mod:`accim.sim.pmv_mixed_mode`, ``mixed_mode=True`` in
    :func:`accim.sim.apmv.apply_apmv_setpoints` and the others): in each zone that has it, the ventilation setpoint of
    the index is the middle of its heating and cooling setpoints (0 instead of a heating setpoint above it or of a
    cooling setpoint below it) plus its offset (``Check2_VentilationSetpoint``); the opening factor that the EMS gives
    to its windows (``Window Opening Factor_<zone>``) is that of its program ``apply_mixed_mode_<zone>``, with the
    values that the EMS reports for the timestep: the index of the zone and its setpoints, whether it is occupied
    (``Occupied hours_<zone>``), and what the program read (the outputs ``Operative Temperature Read by the
    EMS_<zone>``, ``Outdoor Air Temperature Read by the EMS_<zone>``, ``Wind Speed Read by the EMS_<zone>`` and the
    rates of its coils, or the load to the setpoints of its thermostat); each of its windows has that opening factor
    (``Check2_OpeningFactor``, for the zone and for each window). With ``mixed_mode_control='rule'`` and with the
    automatic opening (``ventilation_control=4``), what the index grows for each kelvin is that of the air temperatures
    that its thermostat followed in the previous timestep (``Check2_IndexGrowth``), and its setpoints as operative
    temperatures are those of that growth (``Check2_SetpointTemperatures``; in a zone that nothing cools, the heating
    one is that of its thermostat in the previous timestep, if it had it); the opening and the decision of the rule
    are those of these temperatures, as in the ACCIS (above), and so is the opening that the zone needs, calculated
    again from the two heats that the EMS reports (``Check2_AutomaticOpening``). In the timesteps in which the windows
    have an opening, the schedules of the PMV
    setpoints of its thermostat have -100 and 100, and so have its air temperature setpoints (the outputs *Zone
    Thermostat Heating Setpoint Temperature* and *Cooling*, which that mixed mode requests at timestep frequency), which
    are not -100 and 100 °C in the other timesteps, in which the EMS gives them back to the thermostat
    (``Check2_NoSetpoints``); and its HVAC system neither heats nor cools in the timesteps with an opening
    (``Check2_CoilsOff``): what the EMS read of it at the beginning of the next timestep (the rates of its coils, or
    the load to the setpoints of its thermostat, which are outputs of that mixed mode) is 0, and so are the rates of
    its coils in the timestep, if the outputs have them. With 'default', the values are outputs of the timestep itself,
    so the first timestep is checked too.

    **Check 3 – Setpoints based on the PMV (per zone, models of** :func:`accim.sim.pmv_index.apply_pmv_index_setpoints`,
    **such as those of** :func:`accim.sim.apmv.apply_apmv_setpoints` **and** :func:`accim.sim.apmv.apply_epmv_setpoints`
    **):**
    The EMS calculates the index of each zone at the beginning of each timestep from the PMV of its occupants of the
    previous timestep (*Zone Thermal Comfort Fanger Model PMV* of each People object; in a zone with several, their
    mean weighted by their *People Occupant Count* of the timestep), so these checks need the outputs at timestep
    frequency; the first timestep of each environment (sizing period or run period) is not checked:

    - ``Check3_aPMV``: aPMV = PMV/(1 + λ·PMV) (Yao et al., 2009), with the adaptive coefficient λ of the output
      ``Adaptive Coefficient_<zone>``.
    - ``Check3_ePMV``: ePMV = e·PMV if PMV > 0, and PMV otherwise (Fanger and Toftum, 2002, as accim applies it: on
      the warm side of the scale; on both sides with ``apply_to_heating``), with the expectancy factor e of the output
      ``Expectancy Factor_<zone>`` (1 in the heating season).
    - ``Check3_PMV``: the PMV of the zone of the PMV setpoints is that of the previous timestep.
    - ``Check3_MetabolicFactor`` (ePMV setpoints with ``metabolic_correction=True``, each People object):
      Metabolic Correction Factor = 1 − 0.067·PMV in the cooling season (Fanger and Toftum, 2002), with the PMV of the
      previous timestep between 0 and 3 (the mean of the zones of the People object, weighted by their occupants), and
      1 in the heating season.
    - ``Check3_CorrectedActivity``: Corrected Activity Level = the activity level without the correction (the output
      *Schedule Value* of its schedule, which must be added to the model to check it) times that factor.
    - ``Check3_PpdWeightedHours`` (``report_ppd_weighted_hours=True``, each zone): the PPD-weighted hours of Method C
      of CEN/TR 16798-2:2019, Annex D, ``PPD Weighted Hours_<zone>``: in each occupied timestep (the output
      ``Occupied hours_<zone>``, its length), PPD(PMV)/PPD(PMVlimit) (ISO 7730:2025, formula (5)) if the PMV of the
      previous timestep is at or above the upper limit, or below the lower limit, and 0 otherwise; the limits are the
      setpoints of the index without the tolerances (``<index> Heating Setpoint No Tolerance_<zone>``...) on the scale
      of the PMV: those of the PMV, aPMV/(1 − λ·aPMV) with the λ of the output ``Adaptive Coefficient_<zone>`` (or,
      with ``adaptive_coefficient_by='pmv_sign'``, read from the monitor of the zone, the λ of each side of the scale
      of the program ``set_zone_input_data_<zone>``), and ePMV/e on the side of the scale where the monitor of the
      zone applies the expectancy factor e of the output ``Expectancy Factor_<zone>``.

    **Check 4 – Setpoints against** :func:`accim.sim.preview.compute_setpoints` **(per zone, output IDFs of AddAccis,
    only with** ``epw`` **):**
    The comfort temperature and the setpoints that the EMS of each zone reports (``Comfort Temperature_<zone>``,
    ``Adaptive Cooling Setpoint Temperature_<zone>``... with and without the tolerance) are those that
    ``compute_setpoints`` calculates with the arguments of the zone (its program ``SetInputData_<zone>``), the weather
    file ``epw``, the first day of the RunPeriod and the timesteps per hour of the model; and the running mean outdoor
    temperatures of EnergyPlus (*Zone Thermal Comfort CEN 15251 Adaptive Model Running Average Outdoor Air
    Temperature* and *... ASHRAE 55 ...*) are those of :func:`accim.sim.preview.energyplus_running_means`
    (``Check4_RMOT``, ``Check4_PMOT``, ``Check4_ComfTemp``, ``Check4_ACST``, ``Check4_AHST``, ``Check4_ACSTnoTol``
    and ``Check4_AHSTnoTol``). With the custom model and an outdoor metric other than 'pmot'
    (:mod:`accim.sim.ems.outdoor_metric`), with the comfort standards whose outdoor metric the EMS calculates
    (:data:`accim.sim.ems.standard_lines.BUILT_IN_METRICS`), and with JPN Rijal and JPN Aqilah 2025 in a model whose
    programs of the outdoor metric begin with the values of a weather file (their running mean of EN 16798-1 with α =
    0.8, :data:`accim.sim.ems.standard_lines.WEATHER_FILE_METRICS`), the outdoor metric that the EMS of each zone
    calculates
    (``Tout_metric_<zone>``) is that of ``compute_setpoints`` too (``Check4_Tout_metric``), which begins as the programs
    of the model do (with the values of the weather file given to AddAccis, or with PMOT; with them, T0 of
    'te_ref_nl' is that of the Schedule:File object of that weather file). The static setpoints of JPN
    Aqilah 2025 are those of the inputs StaticAHST and StaticACST of each zone. With the regimes of the
    custom model (:mod:`accim.sim.ems.custom_regimes`), ``compute_setpoints`` gets those of the program
    ``SelectCustomRegime_<zone>`` of each zone, and the number of the regime that the EMS reports
    (``CustomRegime_<zone>``) is that of ``compute_setpoints`` (``Check4_custom_regime``). The conditions 'hvac_off'
    and 'hvac_on' depend on the HVAC system of the simulation in the previous timestep (task B2 of the review of accim
    1.2.0): with the outputs at timestep frequency, ``compute_setpoints`` gets it (``hvac_off``) from the outputs that
    the EMS sensors of the program of the regimes read (the coils of the VRF system of the zone, or the load to the
    setpoints of its thermostat), of the previous timestep, so the regimes and the setpoints are checked; without those
    outputs, and in the first timestep, from the regime reported, so the setpoints are those of the regime reported and
    the regime is checked against the other conditions (the summary says which); with hourly outputs, these zones are
    not checked, since their regime can change from one timestep to the next. They are checked with the
    outputs at timestep frequency, or else hourly, of the last environment of the outputs (the run period). In the
    zones whose setpoints a hook of the backend of the Python API sets (those of the ATHB, of the SET, of comfort
    standard 24 and of the PMV of :mod:`accim.sim.comfort_hooks`, with the program ``ApplyHookSetpoints_<zone>``), the
    setpoints are those of the hook that the model keeps (since accim 1.2.0:
    :func:`accim.sim.comfort_hooks.hook_from_model`, with pythermalcomfort where the hook needs it), calculated again.
    The hook runs in each timestep of the run period with the values that its sensors read at its beginning, taken
    from the outputs at timestep frequency: the relative humidity that the hook itself reports (``HookRH_<zone>``: its
    sensor reads that of the last system timestep, which the outputs of the zone do not give), the running mean
    outdoor temperature of the weather file, the mean radiant temperature, the occupants and the schedules of the
    People objects of the timestep, and the other values of the timestep before. ``compute_setpoints`` gets its
    setpoints (``hook_setpoints``) and gives them to the ACCIS as the program ``ApplyHookSetpoints_<zone>`` does, with
    the tolerance and the minimum and maximum of the setpoints of the zone, so the setpoints of the zone are checked as
    those of the other zones (``Check4_ACST``, ``Check4_AHST``...; in the timesteps in which the hook gives none, they
    are those of the comfort standard of the zone); and the other outputs of the hook are those that it set
    (``Check4_<output>``: ``Check4_ATHB_clo`` and ``Check4_ATHB_met``, the adapted clothing insulation and metabolic
    rate of the ATHB, ``Check4_ATHB_PMV``, ``Check4_SET``, ``Check4_HookPMV``, ``Check4_TSV_causal``, the hours with a
    setpoint at a limit of its range, and, since 2026-12-23, the setpoints of the SET of the hooks of the SET,
    ``Check4_SET_H_SP`` and ``Check4_SET_C_SP`` (the outputs ``SET Heating Setpoint_<zone>`` and ``SET Cooling
    Setpoint_<zone>``, named here after their EMS variables, which have no spaces), in the timesteps in which the hook
    ran, the SET of the zones also with the table of the setpoints, and the inputs of that SET as the hook used
    them, in the timesteps in which it calculated it, ``Check4_SETin_MAT``, ``Check4_SETin_MRT``,
    ``Check4_SETin_Vel``, ``Check4_SETin_RH``, ``Check4_SETin_Met``, ``Check4_SETin_Clo`` and
    ``Check4_SETin_Posture`` (the outputs ``SET Input Air Temperature_<zone>``...)...). These zones need the outputs at timestep frequency, ``HookRH_<zone>`` among
    them (the models prepared with accim 1.2.0 or later have it) and those that the sensors of the hook read
    (:func:`accim.sim.comfort_hooks.add_people_input_outputs` requests those of the zones and of the schedules of the
    People objects, and the occupants are those of the ACCIS, ``People Occupant Count_<zone>``); the summary says
    why a zone is not checked (the model does not keep the arguments of its hook, the hook cannot be made, an output is
    missing, or the zone has the limiter of the drift) and how many timesteps are not (those without a value that the
    hook read). The mean air temperature that the sensors read in the first timestep is that of the timestep before
    the run period, which the outputs have not: the outputs of the hook that depend on it (the index of the zone) are
    not checked in it, nor in any timestep without the outputs of the temperatures of the zone. A zone prepared for a
    hook and simulated without it (``HookRH_<zone>`` is 0 in all the timesteps) is a mismatch (``Check4_hook``), and
    its setpoints are checked as those of its comfort standard; with the fallback of the EMS of the setpoints of the
    SET (:mod:`accim.sim.ems.set_feedback`), whose setpoints depend on the SET of the simulation, it is not checked. The
    values of the outputs are those that the sensors read with all their digits (EnergyPlus 25.1 writes them so in the
    ESO file, and ReadVarsESO in its CSV files), so the bisection of a hook takes the same steps as in the simulation;
    with outputs of fewer digits, a setpoint would differ by the tolerance of the bisection in a timestep in which a
    digit changed one of its comparisons. The time of this check is about that of the hook in the simulation: 2 to 5
    ms per zone and timestep (measured on 2026-12-10 with two days of the sample model; the longest, those of the
    bisection of the SET). In the zones with
    the limiter of the drift of the setpoints (:mod:`accim.sim.ems.drift_limiter`), the setpoints applied depend on the
    indoor temperatures of the simulation, so its targets (``DriftTargetAHST_<zone>`` and ``DriftTargetACST_<zone>``,
    the setpoints of the comfort standard without the tolerance, before the minimum and maximum of the setpoints) are
    those of ``compute_setpoints`` without the minimum and maximum (``Check4_DriftTargetAHST`` and
    ``Check4_DriftTargetACST``), and the setpoints applied are not checked. The running mean
    of ASHRAE 55 of a run period that begins between the 2nd and the 30th of January is that of EnergyPlus 25.1 (with
    the mean of 31 December in place of that of the day before the run period, see
    :func:`accim.sim.preview.energyplus_running_means`); with a .stat file next to the weather file, it is the mean of
    the month of each day in the .stat file, as EnergyPlus takes it when the .stat file is next to the weather file of
    the simulation (the summary says so).

    **Check 5 – The minimum and maximum of the setpoints (per zone, output IDFs of AddAccis):**
    The heating setpoint of the thermostat of each zone with a minimum (``heating_setpoint_minimum``, the input
    ``AHSTmin`` of its program ``SetInputData_<zone>``, see :mod:`accim.sim.ems.setpoint_limits`) is not below the
    minimum plus the tolerance of the setpoints of the zone (``Check5_AHSTmin``), and the cooling setpoint of each zone
    with a maximum (``cooling_setpoint_maximum``, ``ACSTmax``) is not above the maximum minus that tolerance
    (``Check5_ACSTmax``), in the outputs at timestep frequency, or else hourly: the thermostats get the minimum and
    the maximum with the tolerance (finding A19 of the self-audit of 2026-11-11, decided on 2026-11-12). The setpoints
    without the tolerance (the outputs ``..._No Tolerance``, the limits of the comfort band of the hour counters) are
    checked against the minimum and the maximum themselves (``Check5_AHSTmin_noTol`` and ``Check5_ACSTmax_noTol``):
    since finding B5-1 of the review of accim 1.2.0, the minimum and the maximum bound them as well.

    **Check 6 – The long-term discomfort (per zone and building, output IDFs of AddAccis with**
    ``report_long_term_discomfort=True`` **, see** :mod:`accim.sim.ems.long_term_discomfort` **):**
    In each timestep with occupants (the output ``Occupied Hours_<zone>``, the length of the timestep), the outputs
    ``Hours Above Upper Limit_<zone>`` and ``Hours Below Lower Limit_<zone>`` are the length of the timestep if the
    operative temperature of the zone of the previous timestep (that which the EMS reads) is above the cooling setpoint
    without the tolerance (``Adaptive Cooling Setpoint Temperature_No Tolerance_<zone>``), or below the heating
    setpoint without the tolerance (or above and below the limits of ``long_term_range`` that the program of the zone
    has: the constant ones of EN 16798-1, Table B.2, or those of the season of its Table B.5, by the running mean
    outdoor temperature of CEN 15251 of the previous timestep, which needs its output), and ``Degree Hours Above Upper
    Limit_<zone>`` and
    ``Degree Hours Below Lower Limit_<zone>`` are the difference times that length (Methods A and B of CEN/TR
    16798-2:2019, Annex D); in the timesteps without occupants, they are 0 (``Check6_<output>``). The outputs of the
    building (``..._Building``) are the sums of those of the zones. They are checked with the outputs at timestep
    frequency; the first timestep of each environment is not checked.

    :param eso_file_path: Path to the eplusout.eso file.
    :type eso_file_path: str
    :param idf_path: Path to the IDF file used for simulation (to read accim args and window names).
    :type idf_path: str
    :param eplus_install_dir: Path to EnergyPlus installation directory (for ReadVarsESO).
    :type eplus_install_dir: str, optional
    :param tolerance: Temperature tolerance in °C for setpoint checks. Default is 0.1 °C.
    :type tolerance: float
    :param epw: The weather file of the simulation, for check 4 (not done without it).
    :type epw: str, optional
    :param calculation_tolerance: The largest difference between the values that the EMS calculates and those of
        checks 2 to 6 (in °C for the temperatures). Default is 0.001.
    :type calculation_tolerance: float
    :param setpoints_not_met: True to add the timesteps of check 1 to the result. By default they are only in its
        attribute ``attrs['setpoints_not_met']``, since they are not mismatches of the EMS.
    :type setpoints_not_met: bool
    :return: DataFrame with all detected mismatch timesteps, with columns
        ['timestep', 'zone_or_window', 'check', 'description', 'value_found', 'value_expected'].
        Empty DataFrame means all checks passed, if its attribute ``attrs['compared']`` is True; it is False, with
        a warning that says why, when the outputs or the model had nothing to compare. Its attribute
        ``attrs['not_checked']`` has the lines of the summary of what could not be checked (without an output, for
        instance): with any, the rest has passed, not all.
        Its attribute ``attrs['setpoints_not_met']`` is a DataFrame with those columns and the timesteps of
        check 1.
    :rtype: pd.DataFrame
    :raises ValueError: If the model has the changeover from the cooling to the windows of a development version of
        accim, which this version does not know (:func:`accim.sim.ems.mixed_mode_control.check_no_changeover`).
    """

    # ─────────────────────────────────────────────
    # 1. READ THE OUTPUTS OF THE SIMULATION AND THE MODEL
    # ─────────────────────────────────────────────
    print(f"Reading ESO file: {eso_file_path}")
    eso = read_eso_using_readvarseso(
        eso_file_path=eso_file_path,
        eplus_install_dir=eplus_install_dir,
        only_run_period=True,
        cleanup=False,
    )
    if all(frame.empty for frame in eso['data'].values()):
        warnings.warn("No simulation output data found in the ESO file.")
        empty = pd.DataFrame(columns=_MISMATCH_COLUMNS)
        empty.attrs['setpoints_not_met'] = pd.DataFrame(columns=_MISMATCH_COLUMNS)
        empty.attrs['compared'] = False
        empty.attrs['not_checked'] = []
        return empty

    print(f"Reading IDF: {idf_path}")
    from accim.sim.accis import load_idf
    from accim.sim.ems.mixed_mode_control import check_no_changeover
    building = load_idf(idf_path)
    check_no_changeover(building)

    mismatch_rows: List[dict] = []
    summary: List[str] = []

    # ─────────────────────────────────────────────
    # 5.A CHECK 1 – THE SETPOINTS WHILE THE HVAC SYSTEMS ARE ON
    # ─────────────────────────────────────────────
    not_met, messages = _setpoints_not_met(building, eso['data'], tolerance)
    summary += messages
    if messages:
        print("\n--- Check 1: The setpoints of the zones while their HVAC systems are on ---")
        print('\n'.join(messages))
    if setpoints_not_met:
        mismatch_rows.extend(not_met)

    # ─────────────────────────────────────────────
    # 5.B CHECK 2 – THE OPERATION OF THE WINDOWS
    # ─────────────────────────────────────────────
    rows, messages = _window_mismatches(building, eso['data'], calculation_tolerance)
    summary += messages
    if messages:
        print("\n--- Check 2: The operation of the windows (SetWindowOperation_<window>) ---")
        print('\n'.join(messages))
    mismatch_rows.extend(rows)
    # ... with hvac_off_with_windows_open, and with another mixed_mode_control than 'default', neither heating nor
    # cooling while they are open
    rows, messages = _hvac_off_mismatches(building, eso['data'], calculation_tolerance)
    summary += messages
    if messages:
        print("\n--- Check 2: Neither heating nor cooling while the windows are open (ApplyHVACoff_<zone>) ---")
        print('\n'.join(messages))
    mismatch_rows.extend(rows)
    # ... and that of the windows of the mixed mode of the setpoints based on the PMV
    rows, messages = _pmv_window_mismatches(building, eso['data'], calculation_tolerance)
    summary += messages
    if messages:
        print("\n--- Check 2: The operation of the windows (apply_mixed_mode_<zone>) ---")
        print('\n'.join(messages))
    mismatch_rows.extend(rows)

    # ─────────────────────────────────────────────
    # 5.C CHECK 3 – SETPOINTS BASED ON THE PMV
    # ─────────────────────────────────────────────
    timestep_data = eso['data'].get('Timestep')
    rows, messages = _pmv_index_mismatches(building, timestep_data, calculation_tolerance)
    summary += messages
    if messages:
        print("\n--- Check 3: Setpoints based on the PMV (the index of the PMV of the previous timestep) ---")
        print('\n'.join(messages))
    mismatch_rows.extend(rows)

    # ─────────────────────────────────────────────
    # 5.D CHECK 4 – SETPOINTS AGAINST compute_setpoints
    # ─────────────────────────────────────────────
    if epw is not None:
        print("\n--- Check 4: Setpoints and running means against accim.sim.preview.compute_setpoints ---")
        rows, messages = _setpoint_mismatches(building, eso['data'], epw, calculation_tolerance)
        summary += messages
        print('\n'.join(messages))
        mismatch_rows.extend(rows)

    # ─────────────────────────────────────────────
    # 5.E CHECK 5 – THE MINIMUM AND MAXIMUM OF THE SETPOINTS
    # ─────────────────────────────────────────────
    rows, messages = _setpoint_limit_mismatches(building, eso['data'], calculation_tolerance)
    summary += messages
    if messages:
        print("\n--- Check 5: The minimum heating setpoint and the maximum cooling setpoint ---")
        print('\n'.join(messages))
    mismatch_rows.extend(rows)

    # ─────────────────────────────────────────────
    # 5.F CHECK 6 – THE LONG-TERM DISCOMFORT
    # ─────────────────────────────────────────────
    rows, messages = _long_term_mismatches(building, eso['data'], calculation_tolerance)
    summary += messages
    if messages:
        print("\n--- Check 6: The long-term discomfort of the occupied hours ---")
        print('\n'.join(messages))
    mismatch_rows.extend(rows)

    # ─────────────────────────────────────────────
    # 6. RETURN RESULTS
    # ─────────────────────────────────────────────
    # With its columns too when all the checks pass
    result_df = pd.DataFrame(mismatch_rows) if mismatch_rows else pd.DataFrame(columns=_MISMATCH_COLUMNS)
    # The timesteps of check 1, which are not mismatches of the EMS (unless setpoints_not_met asks for them)
    result_df.attrs['setpoints_not_met'] = pd.DataFrame(not_met, columns=_MISMATCH_COLUMNS)
    compared = any(_COMPARED.search(line) for line in summary)
    result_df.attrs['compared'] = compared
    not_checked = [line.strip() for line in summary if _NOT_CHECKED.search(line)]
    result_df.attrs['not_checked'] = not_checked

    if not compared:
        reasons = list(not_checked)
        if not reasons:
            reasons = ['The model has no programs of the ACCIS whose outputs the checks compare.']
        if epw is None:
            reasons.append('Check 4 (the setpoints) needs the weather file: give it with epw.')
        message = 'Nothing was compared, so the simulation is not verified:\n' + '\n'.join(
            f'  - {reason}' for reason in dict.fromkeys(reasons))
        print(f'\n{message}')
        warnings.warn(message, UserWarning, stacklevel=2)
    elif result_df.empty and not_checked:
        print(f"\nNo mismatches detected in what was compared, but not everything was checked: {len(not_checked)} "
              f"line(s) of the summary above say what and why (attrs['not_checked'] of the result).")
    elif result_df.empty:
        print("\nAll checks passed. No mismatches detected.")
    else:
        print(f"\n{len(result_df)} mismatch(es) detected across "
              f"{result_df['check'].nunique()} check type(s).")
        print(result_df.groupby(['zone_or_window', 'check']).size()
              .rename('count').reset_index().to_string(index=False))
    if not_met and not setpoints_not_met:
        print(f"{len(not_met)} timestep(s) with the HVAC system of a zone on and the zone beyond its setpoint "
              f"(check 1): they are not mismatches of the EMS, and they are in attrs['setpoints_not_met'] of the "
              f"result.")

    return result_df


# ─────────────────────────────────────────────────────────────────────────────
# CHECKS 3 AND 4: THE VALUES THAT THE EMS CALCULATES
# ─────────────────────────────────────────────────────────────────────────────

#: The end of the lines of the summary of a check that compared at least one timestep: '... 0 mismatch(es) in 144
#: timesteps' and, for check 1, '...: 2 of 24 hours'
_COMPARED = re.compile(r'\bmismatch\(es\) in [1-9]\d* timesteps|\): \d+ of [1-9]\d* (?:hours|timesteps)$')
#: The lines of the summary of a check that a zone or a window, or the whole model, lacks: "  Not checked: ...",
#: "  'Zone1': not checked, without ..."
_NOT_CHECKED = re.compile(r'^\s*Not checked\b|: not checked\b')
#: The date and time of a row of the outputs of EnergyPlus: 'MM/DD  HH:MM:SS'
_DATE_TIME = re.compile(r'(\d{1,2})/(\d{1,2})\s+(\d{1,2}):(\d{2}):(\d{2})')
#: The program that applies the setpoints of an index of accim.sim.pmv_index to a zone: apply_<index>_<zone>
_PMV_INDEX_PROGRAM = re.compile(r'apply_(aPMV|ePMV|PMV)_(.+)$', re.IGNORECASE)
#: The running mean outdoor temperatures of EnergyPlus, by their columns in accim.sim.preview
_RUNNING_MEANS = {
    'RMOT': 'Zone Thermal Comfort CEN 15251 Adaptive Model Running Average Outdoor Air Temperature',
    'PMOT': 'Zone Thermal Comfort ASHRAE 55 Adaptive Model Running Average Outdoor Air Temperature',
}
#: The output variables of EnergyPlus whose value at the beginning of a timestep, as the EMS sensors of a hook of the
#: setpoints read it (at the calling point of the programs of the ACCIS, BeginTimestepBeforePredictor), is that of the
#: row of the timestep in the outputs: the schedules, the occupants and the mean radiant temperature, which EnergyPlus
#: has for the timestep already. That of the other variables is the value of the previous timestep, the row before (the
#: mean air temperature, the clothing insulation of the dynamic clothing model...); measured with the sample model
#: (``tests/core/test_comfort_hooks.py`` and ``tests/core/test_people_set_inputs.py``)
_SENSORS_OF_THE_ROW = ('SCHEDULE VALUE', 'PEOPLE OCCUPANT COUNT', 'ZONE MEAN RADIANT TEMPERATURE')
#: The relative humidity that the sensors of a hook read is neither (that of the last system timestep of the previous
#: timestep, while its output is the mean of the system timesteps of each row): the hooks report it (``HookRH_<zone>``)
_HUMIDITY_OUTPUT = 'ZONE AIR RELATIVE HUMIDITY'
#: The temperatures of a zone that the sensors of a hook read: the mean air temperature, on which no setpoint depends,
#: and the mean radiant temperature, on which those of the hooks of the SET with ``tr_mode='zone'`` do. Where the others
#: are not known (the mean air temperature of the first timestep, that of the timestep before the run period; or
#: without their outputs), the hook gets a temperature in their place and its outputs that depend on them are not
#: checked
_ZONE_TEMPERATURES = ('ZONE MEAN AIR TEMPERATURE', 'ZONE MEAN RADIANT TEMPERATURE')
_TEMPERATURE_IN_PLACE = 25.0
#: The outputs of the hooks that do not depend on those temperatures (the prefixes of their EMS global variables, in
#: upper case): the adapted clothing insulation and metabolic rate of the ATHB, the hours with a setpoint at a limit of
#: its range, and, since 2026-12-23, the setpoints of the SET (:data:`accim.sim.comfort_hooks.SET_SETPOINT_OUTPUTS`)
#: and the relative humidity, the metabolic rate, the clothing insulation and the posture of the occupants among the
#: inputs of the SET that its hooks report (:data:`accim.sim.comfort_hooks.SET_INPUT_OUTPUTS`: the temperatures of
#: the zone that they read are those temperatures, and the air speed of a hook with ``air_speed_heating`` depends on
#: the SET of the zone)
_TEMPERATURE_FREE_OUTPUTS = ('ATHB_CLO', 'ATHB_MET', 'ATHB_SATURATED', 'SETSATURATED', 'HOOKPMVSATURATED',
                             'SET_H_SP', 'SET_C_SP', 'SETIN_RH', 'SETIN_MET', 'SETIN_CLO', 'SETIN_POSTURE')
#: Of them, those that a hook sets in every timestep in which it runs, whatever its sensors read (the setpoints of the
#: SET, which are its own numbers): they are checked in the rows in which the hook ran in the simulation (those with
#: the relative humidity that it read), and not in the others, in which calculating the hook again would set them too
_RUN_OUTPUTS = ('SET_H_SP', 'SET_C_SP')


def _dates_and_times(timestamps: Sequence[str]) -> Tuple[pd.DatetimeIndex, pd.DatetimeIndex]:
    """The date and time of the end of each row of the outputs of EnergyPlus (``'MM/DD  HH:MM:SS'``; ``24:00:00`` is
    the end of the day, the midnight of the next day), and the date of each row (that of the timestamp, also at
    24:00:00), in the year of :func:`accim.sim.preview.compute_setpoints` (2007, or 2008 if there is a 29 February).

    :raises ValueError: If a timestamp has another format.
    """
    parts = []
    for timestamp in timestamps:
        match = _DATE_TIME.search(str(timestamp))
        if match is None:
            raise ValueError(f'{timestamp!r} is not a date and time of the outputs of EnergyPlus (MM/DD  HH:MM:SS).')
        parts.append([int(value) for value in match.groups()])
    parts = np.array(parts, dtype=np.int64).reshape(-1, 5)
    year = 2008 if ((parts[:, 0] == 2) & (parts[:, 1] == 29)).any() else 2007
    dates = pd.DatetimeIndex(pd.to_datetime(pd.DataFrame({'year': np.full(len(parts), year), 'month': parts[:, 0],
                                                          'day': parts[:, 1]})))
    seconds = parts[:, 2] * 3600 + parts[:, 3] * 60 + parts[:, 4]
    return dates + pd.to_timedelta(seconds, unit='s'), dates


def _environment_starts(datetimes: pd.DatetimeIndex) -> np.ndarray:
    """Whether each row of the outputs is the first one of an environment (a sizing period or a run period): its time
    is not that of the previous row plus one step (the most frequent difference between rows)."""
    starts = np.ones(len(datetimes), dtype=bool)
    if len(datetimes) > 1:
        differences = np.diff(datetimes.asi8)
        starts[1:] = differences != pd.Series(differences).mode().iloc[0]
    return starts


class _Outputs:
    """The outputs of one frequency of :func:`accim.utils.outputs.read_eso_using_readvarseso` (a DataFrame with the
    columns (key, variable, units) and the date and time of each row as its index): their values by key and variable
    (in any case), the date and time of the end of each row, its date, and the first rows of the environments."""

    def __init__(self, frame: pd.DataFrame):
        self.frame = frame
        self.timestamps = [str(timestamp).strip() for timestamp in frame.index]
        self.datetimes, self.dates = _dates_and_times(self.timestamps)
        self.starts = _environment_starts(self.datetimes)
        self._columns = {(str(column[0]).strip().upper(), str(column[1]).strip().upper()): column
                         for column in frame.columns}

    def get(self, key: str, variable: str) -> Optional[np.ndarray]:
        """The values of an output (None if it is not in the outputs)."""
        column = self._columns.get((str(key).strip().upper(), str(variable).strip().upper()))
        return None if column is None else self.frame[column].to_numpy(dtype=float)

    def keys(self, variable: str) -> List[str]:
        """The keys of an output variable."""
        return [str(column[0]) for (_, name), column in self._columns.items() if name == variable.strip().upper()]

    def variable(self, key: str, variable: str) -> Optional[str]:
        """The name of an output variable as the outputs write it (None if it is not in the outputs)."""
        column = self._columns.get((str(key).strip().upper(), str(variable).strip().upper()))
        return None if column is None else str(column[1]).strip()

    def previous(self, values: np.ndarray) -> np.ndarray:
        """The values of the previous row (NaN in the first row of each environment)."""
        result = np.r_[np.nan, values[:-1]]
        result[self.starts] = np.nan
        return result


def _program_lines(program) -> List[str]:
    return [str(line).strip() for line in program.fieldvalues[2:] if str(line).strip()]


def _weighted_mean(values: Sequence[np.ndarray], weights: Sequence[np.ndarray]) -> np.ndarray:
    """The mean of some values weighted by the occupants, or their simple mean where there are none, as the EMS
    programs of accim.sim.pmv_index calculate the PMV of a zone with several People objects."""
    total = sum(weights)
    weighted = sum(value * weight for value, weight in zip(values, weights))
    return np.where(total > 0, weighted / np.where(total > 0, total, 1), sum(values) / len(values))


#: What a line of Check2_CoilsOff says when the EMS reads the load to the setpoints of the thermostat (an HVAC system
#: that is not the VRF of accim), not the rates of the coils: that load is 0 by construction once the thermostat has no
#: setpoints, so the line cannot fail by itself there (the third review of 2026-12-24)
_LOAD_NOTE = (' (the load is what the thermostat asks of the HVAC system: the equipment that does not follow the '
              'thermostat is not seen)')


def _mismatch_rows(timestamps: Sequence[str], found: np.ndarray, expected: np.ndarray, zone: str, check: str,
                   description: str, tolerance: float) -> Tuple[List[dict], str]:
    """The mismatches (the rows whose value differs from the expected one by more than the tolerance; the rows without
    an expected value are not checked), and a line of the summary."""
    difference = np.abs(found - expected)
    checked = np.isfinite(difference)
    bad = np.flatnonzero(checked & (np.where(checked, difference, 0) > tolerance))
    rows = [{
        'timestep': timestamps[position],
        'zone_or_window': zone,
        'check': check,
        'description': f'{description}: {found[position]:.6f} instead of {expected[position]:.6f}',
        'value_found': round(float(found[position]), 6),
        'value_expected': round(float(expected[position]), 6),
    } for position in bad]
    return rows, f"  '{zone}' {check} ({description}): {len(bad)} mismatch(es) in {int(checked.sum())} timesteps"


def _pmv_index_mismatches(building, frame: Optional[pd.DataFrame], tolerance: float) -> Tuple[List[dict], List[str]]:
    """Check 3 of :func:`verify_accim_simulation`: the indices derived from the PMV of the setpoints of
    :mod:`accim.sim.pmv_index`, and the metabolic correction of the ePMV, from the PMV of the previous timestep.

    :param building: The model (eppy).
    :param frame: The outputs at timestep frequency of :func:`accim.utils.outputs.read_eso_using_readvarseso` (None
        if there are none).
    :param tolerance: The largest difference allowed.
    :return: The mismatches, and the lines of the summary (none if the model has no setpoints based on the PMV).
    """
    from accim.constants import EPMV_MET_REDUCTION_PER_PMV
    from accim.data.postprocessing.long_term_discomfort import ppd_from_pmv
    from accim.sim.ems.erl import ErlProgramSet
    from accim.sim.pmv_index import (_MAX_METABOLIC_PMV, PMV_INDICES, PPD_WEIGHTED_HOURS_PROGRAM,
                                     metabolic_correction_names)
    from accim.sim.targets import resolve_targets, sanitize_ems_name
    from accim.utils.people import get_people_objects

    indices = {pmv_index.name.upper(): pmv_index for pmv_index in PMV_INDICES.values()}
    programs = {str(program.Name).upper(): program for program in building.idfobjects['EnergyManagementSystem:Program']}
    zones = []
    for program in building.idfobjects['EnergyManagementSystem:Program']:
        match = _PMV_INDEX_PROGRAM.match(str(program.Name))
        if match is not None and match.group(1).upper() in indices:
            zones.append((indices[match.group(1).upper()], match.group(2)))
    if not zones:
        return [], []
    if frame is None or frame.empty:
        message = ("The setpoints based on the PMV are checked with the outputs at timestep frequency, since the EMS "
                   "calculates the index of each timestep from the PMV of the previous one: add 'timestep' to the "
                   "output_frequencies of the setpoints to check them.")
        warnings.warn(message)
        return [], [f'  Not checked. {message}']
    outputs = _Outputs(frame)
    sensors = {str(sensor.Name).upper(): (str(sensor.OutputVariable_or_OutputMeter_Index_Key_Name),
                                          str(sensor.OutputVariable_or_OutputMeter_Name))
               for sensor in building.idfobjects['EnergyManagementSystem:Sensor']}

    def sensor_values(name: str) -> Tuple[Optional[np.ndarray], str]:
        """The values of the output that an EMS sensor reads, and what is missing if they are not in the outputs."""
        if name.upper() not in sensors:
            return None, f'the EMS sensor {name}'
        key, variable = sensors[name.upper()]
        values = outputs.get(key, variable)
        return values, ('' if values is not None else f"the output '{variable}' of '{key}' at timestep frequency")

    def zone_pmv(suffix: str) -> Tuple[Optional[np.ndarray], str]:
        """The PMV of a zone that the EMS reads at each timestep: that of its People object of the previous timestep
        (with several People objects, their mean weighted by their occupants of the timestep)."""
        if f'PMV_{suffix}'.upper() in sensors:
            pmv, missing = sensor_values(f'PMV_{suffix}')
            return (None, missing) if pmv is None else (outputs.previous(pmv), '')
        values, weights = [], []
        number = 1
        while f'PMV_{suffix}_{number}'.upper() in sensors:
            pmv, missing = sensor_values(f'PMV_{suffix}_{number}')
            occupants, missing_occupants = sensor_values(f'People_Occupant_Count_{suffix}_{number}')
            if pmv is None or occupants is None:
                return None, missing or missing_occupants
            values.append(outputs.previous(pmv))
            weights.append(occupants)
            number += 1
        if not values:
            return None, f'the EMS sensor PMV_{suffix}'
        return _weighted_mean(values, weights), ''

    rows: List[dict] = []
    lines: List[str] = []

    def check(found, expected, zone, name, description):
        new_rows, line = _mismatch_rows(outputs.timestamps, found, expected, zone, name, description, tolerance)
        rows.extend(new_rows)
        lines.append(line)

    with np.errstate(invalid='ignore'):
        pmv_of_zones: Dict[str, np.ndarray] = {}
        for pmv_index, suffix in zones:
            name = pmv_index.name
            pmv, missing = zone_pmv(suffix)
            found = outputs.get('EMS', f'{name}_{suffix}')
            coefficient = (outputs.get('EMS', f'{pmv_index.coefficient_output}_{suffix}')
                           if pmv_index.coefficient_output else None)
            if found is None:
                missing = f"the output '{name}_{suffix}' at timestep frequency"
            elif pmv_index.coefficient_output and coefficient is None:
                missing = f"the output '{pmv_index.coefficient_output}_{suffix}' at timestep frequency"
            if pmv is not None:
                pmv_of_zones[suffix] = pmv
            if pmv is None or missing:
                lines.append(f"  '{suffix}' Check3_{name}: not checked, without {missing}.")
                continue
            if pmv_index.key == 'apmv':
                # Yao et al. (2009)
                check(found, pmv / (1 + coefficient * pmv), suffix, 'Check3_aPMV', 'aPMV = PMV/(1 + lambda*PMV)')
            elif pmv_index.key == 'epmv':
                # Fanger and Toftum (2002): on the warm side of the scale, unless the monitor of the zone applies the
                # expectancy factor to every PMV (apply_to_heating). The argument is not stored in the model: it is
                # read from the lines of the program monitor_ePMV_<zone> of accim.sim.pmv_index, which has an 'if'
                # (e*PMV if PMV > 0) without apply_to_heating and none with it, so this check depends on those lines
                # (finding E2 of section 3.5 of the review of accim 1.2.0)
                monitor = programs.get(f'MONITOR_{name}_{suffix}'.upper())
                both_sides = monitor is not None and not any(
                    line.lower().startswith('if') for line in _program_lines(monitor))
                check(found, np.where((pmv > 0) | both_sides, coefficient * pmv, pmv), suffix, 'Check3_ePMV',
                      'ePMV = e*PMV' if both_sides else 'ePMV = e*PMV if PMV > 0')
            elif pmv_index.key == 'pmv':
                check(found, pmv, suffix, 'Check3_PMV', 'PMV of the previous timestep')
            else:
                lines.append(f"  '{suffix}': no check for the index {name}.")

        # The PPD-weighted hours of Method C of CEN/TR 16798-2 (report_ppd_weighted_hours), of each zone with them
        for pmv_index, suffix in zones:
            if f'{PPD_WEIGHTED_HOURS_PROGRAM}{suffix}'.upper() not in programs:
                continue
            name = pmv_index.name
            found = outputs.get('EMS', f'PPD Weighted Hours_{suffix}')
            hours = outputs.get('EMS', f'Occupied hours_{suffix}')
            lower, upper = (outputs.get('EMS', f'{name} {side} Setpoint No Tolerance_{suffix}')
                            for side in ('Heating', 'Cooling'))
            pmv = pmv_of_zones.get(suffix)
            monitor = programs.get(f'MONITOR_{name}_{suffix}'.upper())
            # The monitor of the aPMV has an 'if' with adaptive_coefficient_by='pmv_sign' (that of the ePMV, without
            # apply_to_heating), as in the checks of the indices above
            monitor_if = monitor is not None and any(line.lower().startswith('if') for line in _program_lines(monitor))
            missing = ''
            if found is None:
                missing = f"the output 'PPD Weighted Hours_{suffix}' at timestep frequency"
            elif hours is None or lower is None or upper is None:
                missing = (f"the outputs 'Occupied hours_{suffix}' and '{name} Heating (and Cooling) Setpoint No "
                           f"Tolerance_{suffix}' at timestep frequency")
            elif pmv is None:
                missing = 'the PMV of the zone'
            elif pmv_index.key == 'apmv' and monitor_if:
                inputs = programs.get(f'SET_ZONE_INPUT_DATA_{suffix}'.upper())
                values = {}
                for line in (_program_lines(inputs) if inputs is not None else []):
                    target, _, value = line[len('set '):].partition('=')
                    values[target.strip().upper()] = value.strip()
                try:
                    coefficients = [float(values[f'ADAP_COEFF_{side}_{suffix}'.upper()])
                                    for side in ('HEATING', 'COOLING')]
                except (KeyError, ValueError):
                    missing = f'the adaptive coefficients of the program set_zone_input_data_{suffix}'
            elif pmv_index.coefficient_output and outputs.get(
                    'EMS', f'{pmv_index.coefficient_output}_{suffix}') is None:
                missing = f"the output '{pmv_index.coefficient_output}_{suffix}' at timestep frequency"
            if missing:
                lines.append(f"  '{suffix}' Check3_PpdWeightedHours: not checked, without {missing}.")
                continue
            if pmv_index.key == 'apmv':
                # The PMV whose aPMV = PMV/(1 + lambda*PMV) is the setpoint (Yao et al., 2009)
                if monitor_if:
                    heating, cooling = coefficients
                else:
                    heating = cooling = outputs.get('EMS', f'{pmv_index.coefficient_output}_{suffix}')
                lower, upper = lower / (1 - heating * lower), upper / (1 - cooling * upper)
            elif pmv_index.key == 'epmv':
                # ePMV = e*PMV on the warm side (on both sides with apply_to_heating, whose monitor has no 'if')
                factor = outputs.get('EMS', f'{pmv_index.coefficient_output}_{suffix}')
                lower, upper = (lower if monitor_if else lower / factor), upper / factor
            ppd = ppd_from_pmv(pmv)
            weight = (np.where(pmv >= upper, ppd / ppd_from_pmv(upper), 0.0)
                      + np.where(pmv < lower, ppd / ppd_from_pmv(lower), 0.0))
            check(found, np.where(np.isnan(pmv), np.nan, weight * hours), suffix, 'Check3_PpdWeightedHours',
                  'PPD(PMV)/PPD(PMV limit) times the occupied hours, Method C of CEN/TR 16798-2')

        # The metabolic correction of the ePMV, of each People object
        corrected_people = []
        for people in get_people_objects(building):
            names = metabolic_correction_names(str(people.Name))
            if names['program'].upper() in programs:
                corrected_people.append((people, names))
        if corrected_people:
            season = None
            inputs_program = programs.get('SET_COOLING_SEASON_INPUT_DATA')
            season_program = programs.get('SET_COOLING_SEASON')
            if inputs_program is not None and season_program is not None:
                # CoolingSeason of each day, with the programs of the model
                erl = ErlProgramSet({'inputs': _program_lines(inputs_program),
                                     'season': _program_lines(season_program)},
                                    global_variables=['CoolingSeason', 'CoolSeasonStart', 'CoolSeasonEnd'])
                erl.run('inputs')
                seasons = {}
                for day in np.unique(outputs.dates.day_of_year):
                    erl.set('DayOfYear', float(day))
                    erl.run('season')
                    seasons[day] = erl.get('CoolingSeason')
                season = np.array([seasons[day] for day in outputs.dates.day_of_year], dtype=float)
            suffixes_of_people: Dict[str, List[str]] = {}
            for target in resolve_targets(building):
                for people_name in target.people_names:
                    suffixes_of_people.setdefault(str(people_name).upper(), []).append(target.ems_suffix)
            for people, names in corrected_people:
                suffix = sanitize_ems_name(str(people.Name))
                factor = outputs.get('EMS', f'Metabolic Correction Factor_{suffix}')
                zone_suffixes = suffixes_of_people.get(str(people.Name).upper(), [])
                pmvs, missing = [], ''
                for zone_suffix in zone_suffixes:
                    pmv = pmv_of_zones.get(zone_suffix)
                    if pmv is None:
                        pmv, missing = zone_pmv(zone_suffix)
                    pmvs.append(pmv)
                weights = []
                if len(zone_suffixes) > 1:
                    for zone_suffix in zone_suffixes:
                        occupants, missing_occupants = sensor_values(f'People_Occupant_Count_{zone_suffix}')
                        weights.append(occupants)
                        missing = missing or missing_occupants
                if factor is None:
                    missing = f"the output 'Metabolic Correction Factor_{suffix}' at timestep frequency"
                elif season is None:
                    missing = 'the EMS programs set_cooling_season_input_data and set_cooling_season'
                elif not zone_suffixes:
                    missing = 'the zones of the People object'
                if missing or any(pmv is None for pmv in pmvs) or any(weight is None for weight in weights):
                    lines.append(f"  '{suffix}' Check3_MetabolicFactor: not checked, without "
                                 f"{missing or 'the PMV of its zones'}.")
                    continue
                mean = pmvs[0] if len(pmvs) == 1 else _weighted_mean(pmvs, weights)
                # Fanger and Toftum (2002): 6.7 % less for each unit of PMV, in the cooling season, between 0 and 3
                expected = 1 - EPMV_MET_REDUCTION_PER_PMV * np.clip(np.where(season == 1, mean, 0), 0,
                                                                    _MAX_METABOLIC_PMV)
                check(factor, expected, suffix, 'Check3_MetabolicFactor',
                      f'1 - {EPMV_MET_REDUCTION_PER_PMV}*PMV in the cooling season')
                base, missing = sensor_values(names['base'])
                corrected = outputs.get('EMS', f'Corrected Activity Level_{suffix}')
                if base is None or corrected is None:
                    missing = missing or f"the output 'Corrected Activity Level_{suffix}' at timestep frequency"
                    lines.append(f"  '{suffix}' Check3_CorrectedActivity: not checked, without {missing}.")
                    continue
                check(corrected, base * expected, suffix, 'Check3_CorrectedActivity',
                      f'activity level*(1 - {EPMV_MET_REDUCTION_PER_PMV}*PMV)')
    return rows, lines


def _timesteps_per_hour(building, outputs: Optional[_Outputs]) -> Optional[int]:
    """The timesteps per hour of a model: those of its Timestep object (6, the default of its field in the IDD, if it
    is empty), or else those of its outputs at timestep frequency (None if it has neither)."""
    timesteps = building.idfobjects['Timestep']
    if timesteps:
        value = str(timesteps[0].Number_of_Timesteps_per_Hour).strip()
        return int(float(value)) if value else 6
    if outputs is not None and len(outputs.datetimes) > 1:
        minutes = pd.Series(np.diff(outputs.datetimes.asi8)).mode().iloc[0] / 6e10
        if minutes > 0 and 60 % minutes == 0:
            return int(60 // minutes)
    return None


def _compute_setpoints_arguments(values: Mapping[str, Any]) -> Dict[str, Any]:
    """The arguments of :func:`accim.sim.preview.compute_setpoints` of a zone, from the values of the variables of its
    program SetInputData_<zone> (``accim.sim.ems.inputs.INPUT_VARIABLES``).

    :raises ValueError: If the tolerances of the cooling and heating setpoints are not opposite, as
        ``setpoint_tolerance`` sets them.
    """
    import inspect
    import math

    from accim.sim.ems.drift_limiter import INPUTS as DRIFT_INPUTS
    from accim.sim.ems.inputs import INPUT_VARIABLES
    from accim.utils.ems_code import get_setpoint_ems_code

    accepted = set(inspect.signature(get_setpoint_ems_code).parameters)
    arguments = {}
    for item in INPUT_VARIABLES:
        # setpoint_tolerance is AHSTtol, and ACSTtol its opposite; compute_setpoints cannot calculate the limiter of the
        # drift of the setpoints, whose targets are its setpoints
        if (item.argument in accepted and item.variable in values and item.variable != 'ACSTtol'
                and item.variable not in DRIFT_INPUTS):
            arguments[item.argument] = values[item.variable]
    if 'ACSTtol' in values and 'AHSTtol' in values and not math.isclose(values['ACSTtol'], -values['AHSTtol']):
        raise ValueError(f"ACSTtol ({values['ACSTtol']}) is not the opposite of AHSTtol ({values['AHSTtol']})")
    return arguments


def _states_of_regimes(reported: np.ndarray, regimes: Sequence[Any]) -> np.ndarray:
    """A state of the HVAC system in the previous timestep (off: True) with which the conditions of some regimes of the
    custom model give the regime reported in each timestep (``CustomRegime_<zone>``, from 1, or 0): that of the first
    condition 'hvac_off' or 'hvac_on' that the program of the regimes evaluates (true for the regime reported, false for
    those before it); False where it gives that regime whatever the state."""
    states = np.zeros(len(reported), dtype=bool)
    rounded = np.where(np.isfinite(reported), np.round(reported), -1).astype(int)
    for number in np.unique(rounded):
        if number < 0:
            continue
        reached = regimes if number == 0 else regimes[:number]
        for index, regime in enumerate(reached, start=1):
            if regime.condition in ('hvac_off', 'hvac_on'):
                holds = index == number
                states[rounded == number] = holds if regime.condition == 'hvac_off' else not holds
                break
    return states


def _hvac_off_states(building, outputs: '_Outputs', rows: np.ndarray, zone: str,
                     regimes: Sequence[Any]) -> Tuple[Optional[np.ndarray], str]:
    """Whether the HVAC system of a zone was off in the timestep before each row of the run period, for the conditions
    'hvac_off' and 'hvac_on' of its regimes (task B2 of the review of accim 1.2.0): off where the outputs that the EMS
    sensors of its program of the regimes read (the coils of its VRF system, ``<zone>_CoolCoil`` and
    ``<zone>_HeatCoil``, or the load to the setpoints of its thermostat, ``<zone>_LoadToSetpoint``: NoH_NoC_reqs) are 0
    in the previous row, the means of the timestep (that load, also where it is negative, if nothing cools the zone:
    :func:`accim.sim.ems.programs.programs_without_cooling`); where they are not, in the first row and without those
    outputs, from the regime that the EMS reports (:func:`_states_of_regimes`). The sensors read the values of the last
    system timestep, which EnergyPlus makes shorter than the timestep of the zone when the HVAC system needs it, so a
    coil that worked in a part of the previous timestep can be 0 for them (measured on 2026-11-18 with the sample model
    in mixed mode: 119 W on average in a timestep, and the regime of the HVAC system off in the next one).

    :return: The states (None if the outputs of the regimes are not there), and the line of the summary (or the reason
        why the zone is not checked).
    """
    from accim.sim.ems.custom_regimes import OUTPUT_PREFIX
    from accim.sim.ems.programs import programs_without_cooling

    reported = outputs.get('EMS', f'{OUTPUT_PREFIX}{zone}')
    if reported is None:
        return None, (f"its regimes have the conditions 'hvac_off' or 'hvac_on', which need the output "
                      f"{OUTPUT_PREFIX}{zone}")
    states = _states_of_regimes(reported[rows], regimes)
    sensors = _ems_sensors(building)
    groups = ((f'{zone}_CoolCoil', f'{zone}_HeatCoil'), (f'{zone}_LoadToSetpoint',))
    names = next((group for group in groups if all(name.upper() in sensors for name in group)), groups[0])
    values = [outputs.get(*sensors[name.upper()]) if name.upper() in sensors else None for name in names]
    if any(value is None for value in values):
        missing = [f"'{sensors[name.upper()][1]}' of '{sensors[name.upper()][0]}'" if name.upper() in sensors
                   else f'the EMS sensor {name}' for name, value in zip(names, values) if value is None]
        return states, (f"the conditions 'hvac_off' and 'hvac_on' of its regimes: the state of its HVAC system in each "
                        f"previous timestep is that of the regime reported ({OUTPUT_PREFIX}{zone}), without "
                        f"{' and '.join(missing)} at timestep frequency, so the setpoints are those of the regime "
                        f"reported and Check4_custom_regime checks the other conditions.")
    if programs_without_cooling(building, zone):
        off, zero = outputs.previous(values[0])[rows] <= 0, 'are 0 or less (nothing cools it)'
    else:
        off, zero = np.all([outputs.previous(value)[rows] == 0 for value in values], axis=0), 'are 0'
    return off | states, (f"the conditions 'hvac_off' and 'hvac_on' of its regimes with its HVAC system in each "
                          f"previous timestep: off where the outputs of {' and '.join(names)} {zero}; where they are "
                          f"not, as the regime reported (the EMS reads the values of the last system timestep).")


class _HookController:
    """What a hook of the setpoints (:mod:`accim.sim.comfort_hooks`) reads and sets in the controller of the backend
    of the Python API of EnergyPlus, with the values of the outputs of a simulation instead of those of EnergyPlus:
    ``get`` gives the value of a variable in the current row (None for a variable that the model has not, as the
    controller of the API does, and where its value is not known; where a variable has a value in its place, that
    value), and ``set`` keeps what the hook sets in the row.

    :param resolve: A function that gives the values of a variable in the rows (its name in upper case; NaN where they
        are not known), or None for a variable that the model has not.
    :param in_place: The values given in place of those of some variables where they are not known, by their names in
        upper case (``resolve`` can add them).
    """

    #: No hook runs after the programs (the hooks of the setpoints check that they are not among them)
    after_programs = ()

    def __init__(self, resolve, in_place: Dict[str, float]):
        self._resolve = resolve
        self._values: Dict[str, Optional[np.ndarray]] = {}
        self.in_place = in_place
        self.row = 0
        #: What the hook has set in the current row, the variables that it got with a value in their place, and those
        #: that it asked for and are not known
        self.written: Dict[str, float] = {}
        self.replaced: set = set()
        self.unknown: set = set()

    def begin(self, row: int) -> None:
        """Begin a row (a timestep)."""
        self.row = row
        self.written, self.replaced, self.unknown = {}, set(), set()

    def get(self, name: str, program: Optional[str] = None) -> Optional[float]:
        name = str(name).upper()
        if name in self.written:
            value = self.written[name]
            return None if np.isnan(value) else value
        if name not in self._values:
            self._values[name] = self._resolve(name)
        values = self._values[name]
        if values is None:
            return None
        value = values[self.row]
        if np.isfinite(value):
            return float(value)
        if name in self.in_place:
            self.replaced.add(name)
            return self.in_place[name]
        self.unknown.add(name)
        return None

    def set(self, name: str, value: Optional[float]) -> None:
        self.written[str(name).upper()] = np.nan if value is None else float(value)


def _hook_zone(name: str, zones: Sequence[str]) -> Optional[str]:
    """The zone of a hook to which an EMS variable belongs (``<prefix>_<zone>``): the longest of the zones with whose
    name it ends, or None."""
    found = [zone for zone in zones if str(name).upper().endswith(f'_{zone}'.upper())]
    return max(found, key=len) if found else None


def _replay_hook(building, outputs: '_Outputs', rows: np.ndarray, running_mean: np.ndarray,
                 timesteps_per_hour: int) -> Tuple[Dict[str, dict], Optional[str]]:
    """What the hook of the setpoints that a model keeps (:func:`accim.sim.comfort_hooks.hook_from_model`, since accim
    1.2.0) set in each timestep of the run period of a simulation, calculated again: the hook runs in each row with
    the values that its sensors read at the beginning of the timestep, taken from the outputs at timestep frequency
    (see :data:`_SENSORS_OF_THE_ROW`): the relative humidity that it reported (``HookRH_<zone>``), the running mean
    outdoor temperature of the weather file, the mean radiant temperature, the occupants and the schedules of the row,
    and the other outputs of the row before; without the output of the variable of a sensor, that of the EMS that
    reports the sensor (the occupants of the ACCIS, ``People Occupant Count_<zone>``).

    :param outputs: The outputs at timestep frequency.
    :param rows: The rows of the run period.
    :param running_mean: The running mean outdoor temperature that the EMS reads in each of those rows (the sensor
        RMOT of the ACCIS: that of the row before, and 0 in the first one).
    :return: By the name of each zone of the hook in upper case, ``{'reason': why the zone cannot be checked, or
        None; 'ran': whether the hook read the relative humidity of the zone in each row of the simulation (it ran);
        'pairs': its setpoints (heating, cooling) in each row, NaN where it gave none; 'unknown': the rows that could
        not be calculated again, without a value that the hook read; 'outputs': the other values that it set, by the
        names of the outputs of their variables in the model, in upper case (those of the variables themselves, but
        for the setpoints of the SET: ``SET HEATING SETPOINT_<zone>``), NaN where it set none or they depend on a
        temperature that is not known; 'labels': the names of the checks of the outputs that are not named after
        their variables, by those names (the variable without the zone: ``SET_H_SP``); 'note': a line for the
        summary}``; and the reason why no zone can be checked (None if they can).
    """
    from accim.sim.comfort_hooks import _CALLING_POINT, hook_from_model
    from accim.sim.ems.hook_setpoints import HUMIDITY_PREFIX, zone_variables

    try:
        hook = hook_from_model(building)
    except (ImportError, ValueError) as error:
        return {}, str(error)
    if hook is None:
        return {}, ('the model does not keep the arguments of its hook, as those prepared with accim 1.2.0 or later '
                    'do (the program HookArguments): prepare it again to check its setpoints')
    zones = list(hook.zones)
    sensors = _ems_sensors(building)
    # The outputs of the EMS that report a sensor, as People Occupant Count_<zone> of the ACCIS (Occ_count_<zone>): at
    # timestep frequency, the variable of the sensor in each row
    reported = {str(output.EMS_Variable_Name).upper(): str(output.Name)
                for output in building.idfobjects['EnergyManagementSystem:OutputVariable']}
    # And those variables as the model writes them
    variables = {str(output.EMS_Variable_Name).upper(): str(output.EMS_Variable_Name)
                 for output in building.idfobjects['EnergyManagementSystem:OutputVariable']}
    count = len(rows)
    # The relative humidity that the hook read in each timestep (0: no hook ran)
    humidities: Dict[str, np.ndarray] = {}
    for zone in zones:
        found = outputs.get('EMS', f'{HUMIDITY_PREFIX}{zone}')
        if found is not None:
            humidities[zone] = np.where(found[rows] > 0, found[rows], np.nan)
    missing: Dict[str, List[str]] = {zone: [] for zone in zones}
    without: Dict[str, List[str]] = {zone: [] for zone in zones}
    in_place: Dict[str, float] = {}
    # The setpoints of the hooks of the SET with tr_mode='zone' depend on the mean radiant temperature
    radiant_setpoints = getattr(hook, 'tr_mode', None) == 'zone'

    def resolve(name: str) -> Optional[np.ndarray]:
        if name == 'RMOT':
            return running_mean
        if name == 'ZONETIMESTEP':
            return np.full(count, 1 / timesteps_per_hour)
        if name == 'WARMUPFLAG':
            return np.zeros(count)
        if name not in sensors:
            return None
        key, variable = sensors[name]
        zone = _hook_zone(name, zones)
        kind = variable.strip().upper()
        if kind == _HUMIDITY_OUTPUT and zone is not None:
            return humidities.get(zone, np.full(count, np.nan))
        replaceable = kind in _ZONE_TEMPERATURES and not (radiant_setpoints and kind == _ZONE_TEMPERATURES[1])
        if replaceable:
            in_place[name] = _TEMPERATURE_IN_PLACE
        found = outputs.get(key, variable)
        if found is None and name in reported:
            found = outputs.get('EMS', reported[name])
        if found is None:
            if zone is not None:
                (without if replaceable else missing)[zone].append(f"'{variable}' of '{key}'")
            return np.full(count, np.nan)
        if any(fragment in kind for fragment in _SENSORS_OF_THE_ROW):
            return found[rows]
        return outputs.previous(found)[rows]

    controller = _HookController(resolve, in_place)
    written: Dict[str, np.ndarray] = {}
    replaced = {zone: np.zeros(count, dtype=bool) for zone in zones}
    unknown = {zone: np.zeros(count, dtype=bool) for zone in zones}
    with warnings.catch_warnings():
        # Those of the hook in a simulation (the ranges of the PMV, a low heating setpoint...)
        warnings.simplefilter('ignore')
        prepare = getattr(hook, 'prepare', None)
        if prepare is not None:
            prepare()
        for position in range(count):
            controller.begin(position)
            hook(controller, _CALLING_POINT)
            for name, value in controller.written.items():
                if name not in written:
                    written[name] = np.full(count, np.nan)
                written[name][position] = value
            for marks, names in ((replaced, controller.replaced), (unknown, controller.unknown)):
                for name in names:
                    zone = _hook_zone(name, zones)
                    if zone is not None:
                        marks[zone][position] = True
    results: Dict[str, dict] = {}
    for zone in zones:
        flag, heating, cooling = (name.upper() for name in zone_variables(zone))
        humidity = f'{HUMIDITY_PREFIX}{zone}'
        if zone not in humidities:
            results[zone.upper()] = {'reason': (
                f'without the output {humidity} at timestep frequency, the relative humidity that the hook read, '
                f'which the models prepared with accim 1.2.0 or later report')}
            continue
        if missing[zone]:
            results[zone.upper()] = {'reason': (
                f"without the output(s) {', '.join(dict.fromkeys(missing[zone]))} at timestep frequency, which the "
                f"sensors of the hook read (accim.sim.comfort_hooks.add_people_input_outputs requests those of the "
                f"zones and of the People objects)")}
            continue
        ran = np.isfinite(humidities[zone])
        # The rows without a value that the hook read cannot be calculated again (those without the humidity are those
        # in which no hook ran)
        lost = unknown[zone] & ran
        given = (written.get(flag, np.full(count, np.nan)) == 1) & ~lost
        empty = np.full(count, np.nan)
        pairs = np.column_stack([np.where(given, written.get(name, empty), np.nan) for name in (heating, cooling)])
        suffix = f'_{zone}'.upper()
        values, labels = {}, {}
        for name, array in written.items():
            if _hook_zone(name, zones) != zone or name in (flag, heating, cooling, humidity.upper()):
                continue
            prefix = name[:-len(suffix)]
            free = prefix in _TEMPERATURE_FREE_OUTPUTS
            expected = np.where(lost | (replaced[zone] & (not free)), np.nan, array)
            if prefix in _RUN_OUTPUTS:
                expected = np.where(ran, expected, np.nan)
            # By the name of the output that reports the variable in the model, which is not always that of the
            # variable (SET Heating Setpoint_<zone> reports SET_H_SP_<zone>): the check of such an output is named
            # after its variable, which has no spaces
            output = str(reported.get(name, name)).upper()
            values[output] = expected
            if output != name:
                labels[output] = variables[name][:-len(suffix)]
        note = (f'the setpoints of the hook that the model keeps ({type(hook).__name__}), calculated again with the '
                f'values that its sensors read at the beginning of each timestep (the relative humidity of {humidity}, '
                f'the running mean outdoor temperature of the weather file and the outputs at timestep frequency): '
                f'given in {int(given.sum())} of {count} timesteps')
        if lost.any():
            note += f'; {int(lost.sum())} timestep(s) are not checked, without a value that the hook read'
        if without[zone]:
            note += (f"; its outputs that depend on the temperatures of the zone are not checked, without the "
                     f"output(s) {', '.join(dict.fromkeys(without[zone]))} at timestep frequency "
                     f"(add_people_input_outputs requests them)")
        results[zone.upper()] = {'reason': None, 'ran': ran, 'pairs': pairs, 'unknown': lost, 'outputs': values,
                                 'labels': labels, 'note': note + '.'}
    return results, None


def _setpoint_mismatches(building, data: Mapping[str, pd.DataFrame], epw: str,
                         tolerance: float) -> Tuple[List[dict], List[str]]:
    """Check 4 of :func:`verify_accim_simulation`: the setpoints of each zone of an output IDF of AddAccis against
    :func:`accim.sim.preview.compute_setpoints`, and the running mean outdoor temperatures of EnergyPlus against
    :func:`accim.sim.preview.energyplus_running_means`, in the last environment of the outputs (the run period).

    :param building: The model (eppy).
    :param data: The outputs of :func:`accim.utils.outputs.read_eso_using_readvarseso`, by frequency.
    :param epw: The weather file of the simulation.
    :param tolerance: The largest difference allowed.
    :return: The mismatches, and the lines of the summary.
    """
    from accim.sim.ems.custom_regimes import (OUTPUT_PREFIX as REGIME_OUTPUT_PREFIX, PROGRAM_PREFIX,
                                              parse_regime_program, uses_hvac_conditions)
    from accim.sim.ems.hook_setpoints import PROGRAM_PREFIX as HOOK_PROGRAM_PREFIX, hook_zones
    from accim.sim.ems.inputs import input_programs, read_inputs
    from accim.sim.ems.set_feedback import PROGRAM_PREFIX as FEEDBACK_PROGRAM_PREFIX, feedback_zones
    from accim.sim.ems.objects import ZONE_SETPOINT_OUTPUT_VARIABLES
    from accim.sim.ems.outdoor_metric import (OUTPUT_PREFIX, begins_with_weather_file, metric_code,
                                              metric_comfort_standards)
    from accim.sim.ems.standard_lines import WEATHER_FILE_METRICS
    from accim.sim.preview import SETPOINT_EMS_VARIABLES, compute_setpoints, energyplus_running_means, stat_file_of

    zone_programs = input_programs(building)
    if not zone_programs:
        return [], ['  Not checked: the model has no programs SetInputData_<zone> (output IDFs of AddAccis).']
    columns_of_variables = {variable: column for column, variable in SETPOINT_EMS_VARIABLES.items()}
    outputs_of_columns = {columns_of_variables[variable]: output
                          for output, (variable, _) in ZONE_SETPOINT_OUTPUT_VARIABLES.items()
                          if variable in columns_of_variables}
    chosen = None
    for frequency in ('Timestep', 'Hourly'):
        frame = data.get(frequency)
        if frame is None or frame.empty:
            continue
        outputs = _Outputs(frame)
        if any(outputs.get('EMS', f'{output}_{zone}') is not None
               for zone in zone_programs for output in outputs_of_columns.values()):
            chosen = frequency, outputs
            break
    if chosen is None:
        return [], ['  Not checked: no setpoints of the zones (Comfort Temperature_<zone>...) at timestep or hourly '
                    'frequency.']
    frequency, outputs = chosen
    run_periods = building.idfobjects['RunPeriod']
    timesteps_per_hour = _timesteps_per_hour(building, outputs if frequency == 'Timestep' else None)
    if not run_periods or timesteps_per_hour is None:
        return [], ['  Not checked: the model has no RunPeriod, or no Timestep object.']
    month, day = int(run_periods[0].Begin_Month), int(run_periods[0].Begin_Day_of_Month)
    start_date = f'{day:02d}/{month:02d}'
    environment = np.cumsum(outputs.starts)
    rows = np.flatnonzero(environment == environment[-1])
    first = outputs.dates[rows[0]]
    if (first.month, first.day) != (month, day):
        return [], [f'  Not checked: the last environment of the outputs begins on {first.day:02d}/{first.month:02d}, '
                    f'not on the first day of the RunPeriod ({start_date}).']
    timestamps = [outputs.timestamps[row] for row in rows]
    datetimes = outputs.datetimes[rows]
    mismatches: List[dict] = []
    lines = [f'  {frequency} outputs from {start_date}, {timesteps_per_hour} timesteps per hour, weather file {epw}']
    stat_file = stat_file_of(epw)
    if stat_file is not None:
        lines.append(f'  Note: {stat_file.name} is next to the weather file: the running mean of ASHRAE 55 (PMOT) is '
                     f'the mean of the month of each day in it, as EnergyPlus takes it when the .stat file is next to '
                     f'the weather file of the simulation (Check4_PMOT, and the setpoints with PMOT).')
    # The running means, those of the first People object (all have the same)
    try:
        running_means = energyplus_running_means(epw, timesteps_per_hour, start_date).set_index('date')
    except ValueError as error:
        return [], lines + [f'  Not checked: {error}']
    for column, variable in _RUNNING_MEANS.items():
        keys = outputs.keys(variable)
        if not keys:
            continue
        expected = running_means[column].reindex(outputs.dates[rows]).to_numpy(dtype=float)
        new_rows, line = _mismatch_rows(timestamps, outputs.get(keys[0], variable)[rows], expected, keys[0],
                                        f'Check4_{column}', f'{column} of energyplus_running_means', tolerance)
        mismatches.extend(new_rows)
        lines.append(line)
    previews: Dict[Tuple, pd.DataFrame] = {}
    # The outdoor metric of the custom model begins with the values of the weather file of AddAccis, or with PMOT
    metric_start = 'epw' if begins_with_weather_file(building) else 'pmot'
    # The zones whose setpoints a hook of the API backend sets (accim.sim.ems.hook_setpoints): those of the hook that
    # the model keeps, calculated again with the values that its sensors read in each timestep, which compute_setpoints
    # gives to the ACCIS as the hook does
    hooked = {zone.upper() for zone in hook_zones(building)}
    feedback = {zone.upper() for zone in feedback_zones(building)}
    replayed: Dict[str, dict] = {}
    not_replayed = None
    if hooked and frequency != 'Timestep':
        not_replayed = 'they are checked with the outputs at timestep frequency'
    elif hooked:
        # The running mean that the EMS reads at the beginning of each timestep: that of the row before, and 0 in the
        # first one (as compute_setpoints takes it)
        of_the_day = running_means['RMOT'].reindex(outputs.dates[rows]).to_numpy(dtype=float)
        replayed, not_replayed = _replay_hook(building, outputs, rows, np.r_[0.0, of_the_day[:-1]], timesteps_per_hour)
    for zone, program in zone_programs.items():
        hook = None
        if zone.upper() in hooked:
            hook = replayed.get(zone.upper(), {'reason': not_replayed or 'it is not a zone of the hook that the '
                                                                         'model keeps'})
            if hook['reason'] is not None:
                lines.append(f"  '{zone}': not checked (its setpoints are those of a hook of the API backend, "
                             f"{HOOK_PROGRAM_PREFIX}{zone}: {hook['reason']}).")
                continue
            if not hook['ran'].any() and zone.upper() in feedback:
                lines.append(f"  '{zone}': not checked (no hook ran in the simulation, in which the output of the "
                             f"relative humidity that it reads is 0: the setpoints are those of the fallback of the "
                             f"EMS, {FEEDBACK_PROGRAM_PREFIX}{zone}).")
                continue
            lines.append(f"  '{zone}': {hook['note']}")
            if not hook['ran'].any():
                # A model prepared for a hook and simulated without it (run_ep and the backend of the API tell of it)
                lines.append(f"  '{zone}' Check4_hook: no hook ran in the simulation (the output of the relative "
                             f"humidity that it reads is 0 in all the timesteps): the setpoints are those of the "
                             f"comfort standard of the zone, which are checked instead of those of the hook.")
                mismatches.append({
                    'timestep': timestamps[0], 'zone_or_window': zone, 'check': 'Check4_hook',
                    'description': f'no hook ran in the simulation of a zone prepared for the setpoints of a hook '
                                   f'({HOOK_PROGRAM_PREFIX}{zone})',
                    'value_found': 0.0, 'value_expected': 1.0})
        try:
            inputs = read_inputs(program)
            arguments = _compute_setpoints_arguments(inputs)
            # The limiter of the drift (accim.sim.ems.drift_limiter): its targets are the setpoints of the comfort
            # standard before the minimum and maximum of the setpoints
            drift = 'DriftMode' in inputs
            if drift and hook is not None:
                lines.append(f"  '{zone}': not checked (the limiter of the drift of the setpoints with the setpoints "
                             f"of a hook).")
                continue
            if drift:
                arguments.pop('heating_setpoint_minimum', None)
                arguments.pop('cooling_setpoint_maximum', None)
            # The regimes of the custom model of the zone (accim.sim.ems.custom_regimes); those of a comfort standard
            # with regimes are those of its definition, and the other comfort standards do not use them
            regime_program = building.getobject('EnergyManagementSystem:Program', f'{PROGRAM_PREFIX}{zone}')
            if regime_program is not None and arguments.get('comfort_standard') == 99:
                arguments['custom_regimes'] = parse_regime_program(regime_program.fieldvalues[2:], zone)
            settings = dict(timesteps_per_hour=timesteps_per_hour, start_date=start_date,
                            frequency='timestep' if frequency == 'Timestep' else 'hourly',
                            outdoor_metric_start=metric_start)
            if uses_hvac_conditions(arguments.get('custom_regimes') or ()):
                # The conditions 'hvac_off' and 'hvac_on' with the HVAC system of the simulation in each previous
                # timestep (task B2 of the review of accim 1.2.0): at timestep frequency only, since the regimes can
                # change from one timestep to the next
                if frequency != 'Timestep':
                    lines.append(f"  '{zone}': not checked (its regimes have the conditions 'hvac_off' or 'hvac_on', "
                                 f"which need the outputs at timestep frequency).")
                    continue
                states, note = _hvac_off_states(building, outputs, rows, zone, arguments['custom_regimes'])
                if states is None:
                    lines.append(f"  '{zone}': not checked ({note}).")
                    continue
                lines.append(f"  '{zone}': {note}")
                if hook is not None:
                    settings['hook_setpoints'] = hook['pairs']
                frame = compute_setpoints(epw, hvac_off=states, **settings, **arguments).set_index('datetime')
            elif hook is not None:
                frame = compute_setpoints(epw, hook_setpoints=hook['pairs'], **settings,
                                          **arguments).set_index('datetime')
            else:
                key = tuple(sorted(arguments.items()))
                if key not in previews:
                    previews[key] = compute_setpoints(epw, **settings, **arguments).set_index('datetime')
                frame = previews[key]
        except (ValueError, TypeError) as error:
            lines.append(f"  '{zone}': not checked ({error}).")
            continue
        preview = frame.reindex(datetimes)
        inside = preview['Tout'].notna().to_numpy()
        if hook is not None:
            # The timesteps that could not be calculated again are not checked
            inside = inside & ~hook['unknown']
        if drift:
            lines.append(f"  '{zone}': the limiter of the drift of the setpoints: its targets are checked, not the "
                         f"setpoints applied.")
            for column, target in (('AHSTnoTol', 'DriftTargetAHST'), ('ACSTnoTol', 'DriftTargetACST')):
                found = outputs.get('EMS', f'{target}_{zone}')
                if found is None:
                    continue
                expected = np.where(inside, preview[column].to_numpy(dtype=float), np.nan)
                new_rows, line = _mismatch_rows(timestamps, found[rows], expected, zone, f'Check4_{target}',
                                                f'{column} of compute_setpoints', tolerance)
                mismatches.extend(new_rows)
                lines.append(line)
        for column, output in outputs_of_columns.items():
            if drift and column in ('ACST', 'AHST', 'ACSTnoTol', 'AHSTnoTol'):
                continue
            found = outputs.get('EMS', f'{output}_{zone}')
            if found is None:
                continue
            # A null value (the comfort temperature of static setpoints) is reported as 0
            expected = np.where(inside, np.nan_to_num(preview[column].to_numpy(dtype=float)), np.nan)
            new_rows, line = _mismatch_rows(timestamps, found[rows], expected, zone, f'Check4_{column}',
                                            f'{output} of compute_setpoints', tolerance)
            mismatches.extend(new_rows)
            lines.append(line)
        # The outdoor metric that the EMS programs calculate (not with 'pmot', which is PMOT): that of the custom
        # model, that of a comfort standard whose outdoor metric the EMS calculates
        # (accim.sim.ems.standard_lines.outdoor_metric_standards), or that of JPN Rijal and JPN Aqilah 2025 with the
        # values of a weather file (accim.sim.ems.standard_lines.WEATHER_FILE_METRICS)
        found = outputs.get('EMS', f'{OUTPUT_PREFIX}{zone}')
        standard = arguments.get('comfort_standard')
        if found is not None and ((standard in metric_comfort_standards()
                                   and metric_code(arguments.get('custom_outdoor_metric', 0)) != 0)
                                  or (standard in WEATHER_FILE_METRICS and metric_start == 'epw')):
            expected = np.where(inside, preview['Tout_metric'].to_numpy(dtype=float), np.nan)
            new_rows, line = _mismatch_rows(timestamps, found[rows], expected, zone, 'Check4_Tout_metric',
                                            f'{OUTPUT_PREFIX}{zone} of compute_setpoints', tolerance)
            mismatches.extend(new_rows)
            lines.append(line)
        # The regime of the custom model of each timestep
        found = outputs.get('EMS', f'{REGIME_OUTPUT_PREFIX}{zone}')
        if found is not None and 'custom_regime' in preview:
            expected = np.where(inside, preview['custom_regime'].to_numpy(dtype=float), np.nan)
            new_rows, line = _mismatch_rows(timestamps, found[rows], expected, zone, 'Check4_custom_regime',
                                            f'{REGIME_OUTPUT_PREFIX}{zone} of compute_setpoints', tolerance)
            mismatches.extend(new_rows)
            lines.append(line)
        # The other outputs of the hook (the adapted clothing insulation and metabolic rate of the ATHB, the index of
        # the zone, its hours at a limit of the range...)
        for name, expected in (hook['outputs'] if hook is not None else {}).items():
            found = outputs.get('EMS', name)
            if found is None:
                continue
            # Its name as the model writes it (ATHB_clo_<zone>: Check4_ATHB_clo), or that of its variable if the
            # output has another name (SET Heating Setpoint_<zone>: Check4_SET_H_SP)
            output = outputs.variable('EMS', name)
            label = hook.get('labels', {}).get(name, output[:-len(zone) - 1])
            new_rows, line = _mismatch_rows(timestamps, found[rows], expected, zone, f'Check4_{label}',
                                            f'{output} of the hook', tolerance)
            mismatches.extend(new_rows)
            lines.append(line)
    return mismatches, lines


def _setpoint_limit_mismatches(building, data: Mapping[str, pd.DataFrame],
                               tolerance: float) -> Tuple[List[dict], List[str]]:
    """Check 5 of :func:`verify_accim_simulation`: the heating setpoint without the tolerance of each zone with a
    minimum (``AHSTmin`` in its program SetInputData_<zone>, :mod:`accim.sim.ems.setpoint_limits`) is not below it, and
    the cooling setpoint without the tolerance of each zone with a maximum (``ACSTmax``) is not above it; and the
    setpoints of its thermostats (with the tolerance) are not below the minimum plus the tolerance of the setpoints of
    the zone, nor above the maximum minus it (:func:`accim.sim.ems.setpoint_limits.thermostat_limits`: finding A19 of
    the self-audit of 2026-11-11, decided on 2026-11-12), in the outputs of the setpoints of the zone at timestep
    frequency, or else hourly (whose means keep the limits too).

    :return: The mismatches, and the lines of the summary (none if no zone has a minimum or a maximum).
    """
    from accim.sim.ems.inputs import input_programs, read_inputs
    from accim.sim.ems.setpoint_limits import thermostat_limits, zone_limits

    limits = {zone: values for zone, values in zone_limits(building).items()
              if any(value is not None for value in values.values())}
    if not limits:
        return [], []
    # The limits of the thermostats: with the tolerance of the setpoints of each zone
    for zone, program in input_programs(building).items():
        if zone in limits:
            inputs = read_inputs(program)
            heating, cooling = thermostat_limits(limits[zone]['AHSTmin'], limits[zone]['ACSTmax'],
                                                 inputs.get('AHSTtol', 0), inputs.get('ACSTtol', 0))
            limits[zone] = dict(limits[zone], AHSTmin_thermostat=heating, ACSTmax_thermostat=cooling)
    outputs_of_limits = {
        'AHSTmin': ('AHSTmin_thermostat', 'Adaptive Heating Setpoint Temperature', np.maximum,
                    'minimum plus the tolerance'),
        'AHSTmin_noTol': ('AHSTmin', 'Adaptive Heating Setpoint Temperature_No Tolerance', np.maximum, 'minimum'),
        'ACSTmax': ('ACSTmax_thermostat', 'Adaptive Cooling Setpoint Temperature', np.minimum,
                    'maximum minus the tolerance'),
        'ACSTmax_noTol': ('ACSTmax', 'Adaptive Cooling Setpoint Temperature_No Tolerance', np.minimum, 'maximum'),
    }
    chosen = None
    for frequency in ('Timestep', 'Hourly'):
        frame = data.get(frequency)
        if frame is not None and not frame.empty:
            outputs = _Outputs(frame)
            if any(outputs.get('EMS', f'{output}_{zone}') is not None
                   for zone in limits for _, output, _, _ in outputs_of_limits.values()):
                chosen = frequency, outputs
                break
    if chosen is None:
        return [], ['  Not checked: no setpoints of the zones (Adaptive Heating Setpoint Temperature_<zone>...) at '
                    'timestep or hourly frequency.']
    frequency, outputs = chosen
    mismatches: List[dict] = []
    lines = [f'  {frequency} outputs']
    for zone, values in limits.items():
        for check, (variable, output, bound, side) in outputs_of_limits.items():
            limit = values.get(variable)
            found = outputs.get('EMS', f'{output}_{zone}')
            if limit is None or found is None:
                continue
            new_rows, line = _mismatch_rows(outputs.timestamps, found, bound(found, float(limit)), zone,
                                            f'Check5_{check}', f'{output}_{zone} within the {side} '
                                            f'{round(float(limit), 10):g}', tolerance)
            mismatches.extend(new_rows)
            lines.append(line)
    return mismatches, lines


def _long_term_mismatches(building, data: Mapping[str, pd.DataFrame],
                          tolerance: float) -> Tuple[List[dict], List[str]]:
    """Check 6 of :func:`verify_accim_simulation`: the long-term discomfort of each zone with the program
    CountLongTermDiscomfort_<zone> (:mod:`accim.sim.ems.long_term_discomfort`), from its occupied hours, its operative
    temperature of the previous timestep and its setpoints without the tolerance (or the constant limits of its
    program, ``long_term_range``), and that of the building, the sums of the zones, in the outputs at timestep
    frequency.

    :return: The mismatches, and the lines of the summary (none if the model has no long-term discomfort).
    """
    from accim.sim.ems.long_term_discomfort import (BUILDING, BUILDING_PROGRAM, OUTPUTS, PROGRAM_PREFIX, RUNNING_MEAN,
                                                    SeasonalRange, model_long_term_limits)

    zones = [str(p.Name)[len(PROGRAM_PREFIX):] for p in building.idfobjects['EnergyManagementSystem:Program']
             if str(p.Name).upper().startswith(PROGRAM_PREFIX.upper())
             and str(p.Name).upper() != BUILDING_PROGRAM.upper()]
    if not zones:
        return [], []
    frame = data.get('Timestep')
    if frame is None or frame.empty:
        return [], ['  Not checked: it needs the outputs at timestep frequency.']
    outputs = _Outputs(frame)
    sensors = {str(sensor.Name).upper(): (str(sensor.OutputVariable_or_OutputMeter_Index_Key_Name),
                                          str(sensor.OutputVariable_or_OutputMeter_Name))
               for sensor in building.idfobjects['EnergyManagementSystem:Sensor']}
    mismatches: List[dict] = []
    lines = ['  Timestep outputs']
    totals: Dict[str, List[np.ndarray]] = {output: [] for output in OUTPUTS}
    constant_limits = model_long_term_limits(building)
    for zone in zones:
        hours = outputs.get('EMS', f'Occupied Hours_{zone}')
        limits = constant_limits.get(zone)
        if limits is None:
            upper = outputs.get('EMS', f'Adaptive Cooling Setpoint Temperature_No Tolerance_{zone}')
            lower = outputs.get('EMS', f'Adaptive Heating Setpoint Temperature_No Tolerance_{zone}')
        elif isinstance(limits, SeasonalRange):
            # The seasonal range (finding A15 of the self-audit of 2026-11-11): the limits of each timestep are those
            # of the running mean outdoor temperature that the EMS reads at its beginning, that of the previous one
            lines.append(f"  '{zone}': the seasonal range of long_term_range, {limits.heating[0]} to "
                         f"{limits.heating[1]} °C with a running mean outdoor temperature below "
                         f"{limits.heating_below} °C, {limits.cooling[0]} to {limits.cooling[1]} °C above "
                         f"{limits.cooling_above} °C, and {limits.heating[0]} to {limits.cooling[1]} °C between them.")
            sensor = sensors.get(RUNNING_MEAN.upper())
            running_mean = None if sensor is None else outputs.get(*sensor)
            if running_mean is None:
                lower = upper = None
            else:
                season = outputs.previous(running_mean)
                lower = np.where(season < limits.heating_below, limits.heating[0],
                                 np.where(season > limits.cooling_above, limits.cooling[0], limits.heating[0]))
                upper = np.where(season < limits.heating_below, limits.heating[1],
                                 np.where(season > limits.cooling_above, limits.cooling[1], limits.cooling[1]))
                # No limits in the first timestep of each environment, whose running mean is that of the warm-up days
                lower, upper = (np.where(np.isnan(season), np.nan, values) for values in (lower, upper))
        else:
            lower, upper = limits
            lines.append(f"  '{zone}': the constant range of long_term_range, {lower} to {upper} °C.")
        sensor = sensors.get(f'{zone}_OpT'.upper())
        temperature = None if sensor is None else outputs.get(*sensor)
        found = {output: outputs.get('EMS', f'{output}_{zone}') for output in OUTPUTS}
        for output, values in found.items():
            totals[output].append(values)
        if any(values is None for values in (hours, upper, lower, temperature)):
            lines.append(f"  '{zone}': not checked, without its occupied hours, setpoints without the tolerance (or "
                         f"the running mean outdoor temperature of its seasonal range) or operative temperature at "
                         f"timestep frequency.")
            continue
        previous = outputs.previous(temperature)
        occupied = hours > 0
        above = occupied & (previous > upper)
        below = occupied & (previous < lower)
        expected = {
            'Hours Above Upper Limit': np.where(above, hours, 0.0),
            'Hours Below Lower Limit': np.where(below, hours, 0.0),
            'Degree Hours Above Upper Limit': np.where(above, (previous - upper) * hours, 0.0),
            'Degree Hours Below Lower Limit': np.where(below, (lower - previous) * hours, 0.0),
        }
        for output, values in found.items():
            if values is None:
                lines.append(f"  '{zone}' Check6_{output}: not checked, without the output {output}_{zone}.")
                continue
            # The first timestep of each environment, whose previous temperature is that of the warm-up days
            reference = np.where(np.isnan(previous), np.nan, expected[output])
            new_rows, line = _mismatch_rows(outputs.timestamps, values, reference, zone, f'Check6_{output}',
                                            f'{output}_{zone} from the operative temperature of the previous '
                                            f'timestep', tolerance)
            mismatches.extend(new_rows)
            lines.append(line)
    for output, values in totals.items():
        found = outputs.get('EMS', f'{output}_{BUILDING}')
        if found is None or any(value is None for value in values):
            lines.append(f"  '{BUILDING}' Check6_{output}: not checked, without the outputs of the building and of "
                         f"all the zones.")
            continue
        new_rows, line = _mismatch_rows(outputs.timestamps, found, sum(values), BUILDING, f'Check6_{output}',
                                        f'{output}_{BUILDING}, the sum of the zones', tolerance)
        mismatches.extend(new_rows)
        lines.append(line)
    return mismatches, lines


# ─────────────────────────────────────────────────────────────────────────────
# CHECKS 1 AND 2: THE SETPOINTS WHILE THE SYSTEMS ARE ON, AND THE OPERATION OF THE WINDOWS
# ─────────────────────────────────────────────────────────────────────────────

#: The columns of the tables of :func:`verify_accim_simulation`
_MISMATCH_COLUMNS = ['timestep', 'zone_or_window', 'check', 'description', 'value_found', 'value_expected']
#: The program of a window or door in mixed mode is this prefix and its name in the EMS
_WINDOW_PROGRAM_PREFIX = 'SetWindowOperation_'
#: The EMS actuator of the opening of a window or door is its name in the EMS and this suffix
_WINDOW_ACTUATOR_SUFFIX = '_VentOpenFact'
#: Without EMS sensors of the coils of a zone (those of the VRF systems of accim), the outputs that tell whether its
#: system cools or heats: fragments of their variables, of the keys that have that of the zone, in this order
_COOLING_OUTPUTS = ('Cooling Coil Total Cooling Rate', 'VRF Heat Pump Cooling Electricity', 'Cooling Rate')
_HEATING_OUTPUTS = ('Heating Coil Heating Rate', 'VRF Heat Pump Heating Electricity', 'Heating Rate')
#: The outputs of the zone that the programs of the windows read and the standard outputs lack, and those of the site
#: that check 2 takes instead of them
_SITE_OUTPUTS = {'Zone Outdoor Air Drybulb Temperature': 'Site Outdoor Air Drybulb Temperature',
                 'Zone Outdoor Air Wind Speed': 'Site Wind Speed'}


def _ems_sensors(building) -> Dict[str, Tuple[str, str]]:
    """The output that each EMS sensor of a model reads (its key and its variable), by the name of the sensor in
    upper case."""
    return {str(sensor.Name).upper(): (str(sensor.OutputVariable_or_OutputMeter_Index_Key_Name),
                                       str(sensor.OutputVariable_or_OutputMeter_Name))
            for sensor in building.idfobjects['EnergyManagementSystem:Sensor']}


def _window_names(building) -> List[str]:
    """The windows and doors of a model in mixed mode, by their names in the EMS: those of their programs
    SetWindowOperation_<window>."""
    prefix = _WINDOW_PROGRAM_PREFIX.upper()
    return [str(program.Name)[len(prefix):] for program in building.idfobjects['EnergyManagementSystem:Program']
            if str(program.Name).upper().startswith(prefix)]


def _zones_with_accis(building) -> Dict[str, str]:
    """The zones with the ACCIS, by their names in the EMS (those of their sensors <zone>_OpT, without those of the
    windows): the key of their outputs, which can have ':' (``Block1:Zone1`` for the zone ``Block1_Zone1``)."""
    windows = {name.upper() for name in _window_names(building)}
    return {str(sensor.Name)[:-4]: str(sensor.OutputVariable_or_OutputMeter_Index_Key_Name)
            for sensor in building.idfobjects['EnergyManagementSystem:Sensor']
            if str(sensor.Name).endswith('_OpT') and str(sensor.Name)[:-4].upper() not in windows}


def _setpoints_not_met(building, data: Mapping[str, pd.DataFrame],
                       tolerance: float) -> Tuple[List[dict], List[str]]:
    """Check 1 of :func:`verify_accim_simulation`: the timesteps in which the HVAC system of a zone cools and the
    operative temperature of the zone is above its cooling setpoint (that of its thermostat, the schedule
    ``ACST_Sch_<zone>``) by more than the tolerance, or heats and it is below its heating setpoint
    (``AHST_Sch_<zone>``) by more than it, in the outputs at timestep frequency, or else hourly.

    They are not mismatches of the EMS: the system is on and does not hold the setpoint (its capacity, or its
    response to a change of the setpoint or of the loads). Whether the system cools or heats is read in the outputs of
    the EMS sensors of its coils (``<zone>_CoolCoil`` and ``<zone>_HeatCoil``, those of the VRF systems of accim), or
    else in the first output whose key has that of the zone and whose variable has one of :data:`_COOLING_OUTPUTS`
    (:data:`_HEATING_OUTPUTS`).

    :param building: The model (eppy).
    :param data: The outputs of :func:`accim.utils.outputs.read_eso_using_readvarseso`, by frequency.
    :param tolerance: The difference between the operative temperature and the setpoint that is allowed (°C).
    :return: The rows of those timesteps (with the columns of the mismatches), and the lines of the summary (none if
        the model has no zones with the ACCIS).
    """
    zones = _zones_with_accis(building)
    if not zones:
        return [], []
    sensors = _ems_sensors(building)
    chosen = None
    for frequency in ('Timestep', 'Hourly'):
        frame = data.get(frequency)
        if frame is not None and not frame.empty:
            outputs = _Outputs(frame)
            if any(outputs.get(*sensors[f'{zone}_OPT'.upper()]) is not None for zone in zones):
                chosen = frequency, outputs
                break
    if chosen is None:
        return [], ['  Not checked: no operative temperature of the zones (Zone Operative Temperature) at timestep or '
                    'hourly frequency.']
    frequency, outputs = chosen
    unit = 'timesteps' if frequency == 'Timestep' else 'hours'
    names = {f'{column[0]}:{column[1]}': column for column in outputs.frame.columns}

    def rate(zone: str, key: str, sensor: str, fragments: Sequence[str]) -> Optional[np.ndarray]:
        """What the system of a zone cools or heats: the output of its EMS sensor, or else the first output whose key
        has that of the zone and whose variable has one of the fragments."""
        if f'{zone}_{sensor}'.upper() in sensors:
            values = outputs.get(*sensors[f'{zone}_{sensor}'.upper()])
            if values is not None:
                return values
        for fragment in fragments:
            name = _find_column(names, key, fragment)
            if name is not None:
                return outputs.frame[names[name]].to_numpy(dtype=float)
        return None

    rows: List[dict] = []
    lines = [f'  {frequency} outputs']
    for zone, key in zones.items():
        temperature = outputs.get(*sensors[f'{zone}_OPT'.upper()])
        cooling_setpoint = outputs.get(f'ACST_Sch_{zone}', 'Schedule Value')
        heating_setpoint = outputs.get(f'AHST_Sch_{zone}', 'Schedule Value')
        cooling, heating = rate(zone, key, 'CoolCoil', _COOLING_OUTPUTS), rate(zone, key, 'HeatCoil', _HEATING_OUTPUTS)
        missing = []
        if temperature is None:
            missing.append(f"the operative temperature of '{key}'")
        if cooling_setpoint is None or heating_setpoint is None:
            missing.append(f'the setpoints of its thermostat (the Schedule Value of ACST_Sch_{zone} and '
                           f'AHST_Sch_{zone})')
        if cooling is None and heating is None:
            missing.append('an output of what its HVAC system cools or heats (the rates of its coils)')
        if missing:
            lines.append(f"  '{zone}': not checked, without {' and '.join(missing)}.")
            continue
        found: List[Tuple[int, int, dict]] = []
        for order, (check, active, setpoint, word, name, above) in enumerate((
                ('Check1_Cooling', cooling, cooling_setpoint, 'Cooling', 'ACST', True),
                ('Check1_Heating', heating, heating_setpoint, 'Heating', 'AHST', False))):
            if active is None:
                lines.append(f"  '{zone}' {check}: not checked, without an output of what its HVAC system "
                             f"{'cools' if above else 'heats'}.")
                continue
            with np.errstate(invalid='ignore'):
                beyond = (temperature > setpoint + tolerance) if above else (temperature < setpoint - tolerance)
                positions = np.flatnonzero((active > 0) & beyond)
            for position in positions:
                limit = setpoint[position] + tolerance if above else setpoint[position] - tolerance
                found.append((int(position), order, {
                    'timestep': outputs.timestamps[position],
                    'zone_or_window': zone,
                    'check': check,
                    'description': (f"{word} active (rate={active[position]:.2f} W) but OpT "
                                    f"({temperature[position]:.2f} °C) {'>' if above else '<'} {name} "
                                    f"({setpoint[position]:.2f} °C) {'+' if above else '-'} tolerance "
                                    f"({tolerance} °C)"),
                    'value_found': round(float(temperature[position]), 4),
                    'value_expected': f"{'<=' if above else '>='} {limit:.2f} °C",
                }))
            state = 'cooled and above its cooling' if above else 'heated and below its heating'
            lines.append(f"  '{zone}' {check} ({state} setpoint by more than {tolerance:g} °C): {len(positions)} of "
                         f"{len(temperature)} {unit}")
        rows.extend(row for _, _, row in sorted(found, key=lambda item: item[:2]))
    return rows, lines


def _rule_ventilates(values: Mapping[str, Any], calm: np.ndarray, control: Mapping[str, Any]
                     ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Whether the windows of a zone with ``mixed_mode_control='rule'`` are open in each timestep, as its program
    ApplyWindowRule_<zone> decides it (:func:`accim.sim.ems.window_rule.rule_lines`; or its program
    apply_mixed_mode_<zone>, with the setpoints based on the PMV: :func:`_pmv_mixed_mode_opening`), from the values that
    it reads (those of :func:`_window_opening`, ``air``, of the previous timestep, ``radiant`` and ``heating_setpoint``)
    and ``control``: ``cooled`` and ``heated`` (what its HVAC system cooled and heated in the previous timestep, W),
    ``found`` (the opening factor that EnergyPlus reports for the window) and ``factor`` (the opening factor that the
    window would have in each timestep). In a zone that nothing cools (``without_cooling`` among the values), without
    the condition [5] of the rule.

    What the rule measures in each opening is calculated from the timesteps in which the window was open in the
    outputs (``found``), so a mismatch in a timestep does not bring others after it. At the beginning of an
    environment it is not known: the warm-up days, whose outputs EnergyPlus does not report, left it. Each condition
    is then true, false or not known, and the timestep is checked if those that are known decide.

    :return: Whether they are open, whether the timestep is checked, and the decision (``WinReason_<zone>``, nan where
        it is not known).
    """
    operative, outdoor, radiant, found = values['operative'], values['outdoor'], values['radiant'], control['found']
    count = len(operative)
    factors = np.broadcast_to(np.asarray(control['factor'], dtype=float), (count,))
    ventilates, checked = np.zeros(count, dtype=bool), np.zeros(count, dtype=bool)
    reasons = np.full(count, np.nan)
    nan = float('nan')
    # The state, nan while it is not known: the timesteps open, from the cooling (2) or not (1; 0 once measured), the
    # effect and its opening factor, the excess, the last opening factor and the drop
    steps = source = effect = effect_at = excess = last = drop = nan

    def exceeds(value: float, limit: float) -> Optional[bool]:
        return None if np.isnan(value) else bool(value >= limit)

    for row in range(count):
        if row == 0 or not np.isfinite(operative[row]):
            # The first timestep of an environment
            source = effect = effect_at = excess = last = drop = nan
            steps = nan if found[row] > 0 else 0
            continue
        level, air, surfaces, factor = operative[row], outdoor[row], radiant[row], factors[row]
        cooling, heating = values['cooling_setpoint'][row], values['heating_setpoint'][row]
        middle = values['ventilation_setpoint'][row]
        air_before = outdoor[row - 1]
        trend = 2 * level - operative[row - 1]                      # nan in the second timestep of an environment
        was_open = steps != 0                                       # (nan: open for a number of timesteps not known)
        if was_open:
            if steps == 1:
                drop = max(0.0, radiant[row - 1] - surfaces)
            if surfaces - air_before > 2 * abs(surfaces - level):
                wide = surfaces - air_before > cooling - heating
                now = (surfaces - level) / (surfaces - air_before)
                if source == 2 or wide:
                    if source > 0 or now < effect:
                        effect, effect_at = now, last
                    elif np.isnan(source) or np.isnan(effect):
                        effect = effect_at = nan
                    source = 0
                elif np.isnan(source):
                    effect = effect_at = nan
            excess = values['air'][row] - air_before
            hot: Optional[bool] = exceeds(trend, cooling)
            if steps == 1:
                cold: Optional[bool] = level <= heating
            else:
                cold = None if np.isnan(trend) else bool(trend <= heating)
                if np.isnan(steps) and cold != (level <= heating):
                    cold = None
            below: Optional[bool] = bool(surfaces <= middle)
        else:
            now = effect * factor / effect_at if factor < effect_at else effect
            over = excess * last / factor if 0 < factor < last else excess
            hottest = max(surfaces - now * (surfaces - air), (surfaces + air + over) / 2)
            hot = exceeds(nan if np.isnan(now) or np.isnan(over) or np.isnan(last) or np.isnan(effect_at) else hottest,
                          cooling)
            if not control['cooled'][row] > 0 and hot is not False:
                # The smaller of it and of the trend
                trending = exceeds(trend, cooling)
                hot = False if trending is False else (None if hot is None or trending is None else hot)
            # A drop above 0 lowers both
            below = True if level <= middle or surfaces <= middle else (
                None if np.isnan(drop) else bool(surfaces - drop <= middle))
            cold = True if (air + surfaces) / 2 <= heating else (
                None if np.isnan(drop) else bool((air + surfaces - drop) / 2 <= heating))
        if values.get('without_cooling'):
            hot = False                                             # its program does not ask it
        nobody = not values['occupants'][row] > 0 or values['design_day'][row] == 1
        other = bool(control['heated'][row] > 0 or not air > values['minimum_outdoor'][row] or not calm[row]
                     or not factor > 0)
        # The outdoor air with which that of the zone, of the previous timestep, is compared: with the windows open, also
        # that of the previous timestep
        outside = air_before if was_open else air
        conditions = ((0, nobody), (2, bool(outside >= values['air'][row])), (3, below), (4, cold), (5, hot), (6, other))
        holds = [holding for _, holding in conditions]
        if True in holds:
            checked[row] = True
            first = holds.index(True)
            if None not in holds[:first]:
                reasons[row] = conditions[first][0]
        elif None not in holds:
            checked[row] = ventilates[row] = True
            reasons[row] = 1
        # The state for the next timestep, with the window of the outputs
        if found[row] > 0:
            if not was_open:
                source = 2 if control['cooled'][row] > 0 else 1
            steps, last = steps + 1, factor
        else:
            steps = 0
    return ventilates, checked, reasons


def _automatic_opening(values: Mapping[str, Any], was_open: np.ndarray) -> np.ndarray:
    """The opening of the windows of a zone with ventilation control 4 in each timestep, as its program
    SetAutoOpening_<zone> calculates it (:func:`accim.sim.ems.auto_opening.opening_program_lines`), from the values that
    it reads (those of :func:`_window_opening`), ``heat`` and ``full`` among them (the heat to remove and that which the
    windows would take away open in full, W, that the EMS reports), and whether the windows were open in the previous
    timestep (from the outputs)."""
    from accim.sim.ems.auto_opening import LEAST_TO_OPEN, MIN_OPENING

    heat, full = values['heat'], values['full']
    with np.errstate(invalid='ignore', divide='ignore'):
        opening = np.where(heat <= 0, 0.0, np.where(full <= heat, 1.0, heat / full))
        shut = (values['operative'] <= values['ventilation_setpoint']) | (opening < LEAST_TO_OPEN)
        opening = np.where((opening < MIN_OPENING) | (~was_open & shut), 0.0, opening)
    return np.where(np.isfinite(values['operative'] + heat + full), opening, np.nan)


def _automatic_ventilates(values: Mapping[str, Any], calm: np.ndarray, was_open: np.ndarray, heated: np.ndarray
                          ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Whether the windows of a zone with ventilation control 4 and ``mixed_mode_control='rule'`` are open in each
    timestep, as its program ApplyWindowRule_<zone> decides it
    (:func:`accim.sim.ems.window_rule.automatic_rule_program_lines`), from the values that it reads (those of
    :func:`_automatic_opening`, ``radiant`` and ``heating_setpoint``), ``automatic`` (that opening) and ``if_open`` (the
    operative temperature that the EMS expects with it) among them, whether they were open in the previous timestep and
    what the HVAC system of the zone heated in it (W). In the mixed mode of the setpoints based on the PMV, also from
    ``just_open`` (whether they had just opened, 1 or 0, or NaN if it is not known: :func:`_just_open`): once they have
    been open for some time, what the zone is at closes them too.

    :return: As :func:`_rule_ventilates`.
    """
    from accim.sim.ems.window_rule import AUTOMATIC_MARGIN

    operative, outdoor, opening = values['operative'], values['outdoor'], values['automatic']
    pmv = 'just_open' in values
    just_open = values['just_open'] if pmv else np.zeros(len(opening))
    known = np.isfinite(opening + values['if_open'] + values['radiant'] + just_open)
    with np.errstate(invalid='ignore'):
        # The outdoor air takes no heat from the zone if the air of the zone would not be warmer than it
        not_cooler = values['if_open'] <= (values['radiant'] + outdoor) / 2
        warmest = np.where(was_open & ~(just_open > 0),
                           np.maximum(values['if_open'], operative) if pmv else values['if_open'],
                           values['if_open'] + AUTOMATIC_MARGIN)
        # (the program of a zone that nothing cools does not ask it)
        hot = (warmest >= values['cooling_setpoint']) & (not values.get('without_cooling'))
        reasons = np.select(
            [~(values['occupants'] > 0) | (values['design_day'] == 1), not_cooler, opening <= 0,
             was_open & (operative <= values['heating_setpoint']), hot,
             (heated > 0) | ~(outdoor > values['minimum_outdoor']) | ~calm], [0.0, 2.0, 3.0, 4.0, 5.0, 6.0], 1.0)
    return reasons == 1, known, np.where(known, reasons, np.nan)


def _just_open(opening: np.ndarray, starts: np.ndarray, hours: float) -> np.ndarray:
    """Whether the windows of a zone with the setpoints based on the PMV, ``mixed_mode_control='rule'`` and the
    automatic opening had just opened in each timestep (1 or 0), as its program ``apply_mixed_mode_<zone>`` counts it:
    in the first half an hour of each opening, or the first timestep if it is longer, after that in which they open
    (:data:`accim.sim.pmv_mixed_mode.JUST_OPEN`).

    :param opening: The opening factor of its windows in each timestep.
    :param starts: The first timestep of each environment, before which the warm-up days could leave the windows open:
        it is NaN while that can matter.
    :param hours: The length of the timesteps.
    """
    from accim.sim.pmv_mixed_mode import JUST_OPEN

    most = max(hours, JUST_OPEN)
    found, left, unknown = np.empty(len(opening)), 0.0, 0.0
    for row, factor in enumerate(opening):
        if starts[row]:
            left, unknown = 0.0, most + hours
        found[row] = np.nan if unknown > 0.01 else float(left > 0.01)
        if not factor > 0:
            left = unknown = 0.0
        elif unknown > 0.01:
            unknown -= hours
        else:
            left = left - hours if row and opening[row - 1] > 0 else most
    return found


def _opening_factor(values: Mapping[str, Any]) -> np.ndarray:
    """The opening factor of SetMyVOF_<window> in each timestep, by the difference between the operative temperature of
    the zone and the outdoor air temperature (see :func:`_window_opening`)."""
    operative, outdoor = values['operative'], values['outdoor']
    with np.errstate(invalid='ignore', divide='ignore'):
        slope = (1 - values['MultiplierVOF']) / (values['MinTempDiffVOF'] - values['MaxTempDiffVOF'])
        difference = operative - outdoor
        return np.where(outdoor > operative, 0.0,
                        np.where(difference > values['MaxTempDiffVOF'], values['MultiplierVOF'],
                                 np.where(difference < values['MinTempDiffVOF'], 1.0,
                                          slope * difference - slope * values['MinTempDiffVOF'] + 1)))


def _opening_decided(decision: Optional[np.ndarray], factor: np.ndarray) -> np.ndarray:
    """The opening factor that the windows of a zone with ``mixed_mode_control='rule'`` have in each timestep by the
    decision that the EMS reports (``Window Decision_<zone>``): for the timesteps in which the check does not know what
    the rule decides, until the first opening of an environment (:func:`_rule_ventilates`). The program of the zone
    writes both at once, and nothing else closes the windows if it decides to open them (1): the wind and an opening
    factor of 0 are decisions of their own (6), as the zone without occupants and the design days (0). Until 2026-12-29
    those timesteps were not checked, and a zone whose windows never opened had no mismatches, whatever it decided.

    :param decision: That decision, or None without it in the outputs: nan then.
    :param factor: The opening factor of the windows if they are open.
    """
    if decision is None:
        return np.full(len(factor), np.nan)
    return np.where(np.isfinite(decision), np.where(decision == 1, factor, 0.0), np.nan)


def _factor_if_open(vent_ctrl: int, values: Mapping[str, Any]) -> np.ndarray:
    """The opening factor that a window of a zone with ``mixed_mode_control='rule'`` has in each timestep if its zone
    has it open: 1 with ventilation controls 0 and 1, and that of SetMyVOF_<window> with 2 and 3, but where the outdoor
    air is not cooler than the operative temperature of the zone: the rule can open there, if the air of the zone is
    warmer than its surfaces, and opens fully. With ventilation control 4 it is that which its zone needs
    (:func:`_automatic_opening`), with 'default' too."""
    if vent_ctrl in (0, 1):
        return np.ones(len(values['operative']))
    if vent_ctrl == 4:
        return values['automatic']
    with np.errstate(invalid='ignore'):
        return np.where(values['outdoor'] < values['operative'], _opening_factor(values), 1.0)


def _window_opening(hvac_mode: int, vent_ctrl: int, values: Mapping[str, np.ndarray],
                    decided: Optional[Tuple[np.ndarray, np.ndarray]] = None) -> Optional[np.ndarray]:
    """The opening factor that the programs SetMyVOF_<window> and SetWindowOperation_<window> of a window give in
    each timestep (:data:`accim.sim.ems.program_lines.SET_MY_VOF` and ``SET_WINDOW_OPERATION``), from the values that
    they read: ``operative`` (the operative temperature of the zone, of the previous timestep), ``hvac_off`` (whether
    its HVAC system neither heated nor cooled in the previous timestep), ``outdoor`` and ``wind`` (the outdoor air
    temperature and the wind speed of the zone), ``occupants``, ``cooling_setpoint`` (roundedACST),
    ``cooling_setpoint_no_tolerance`` (ACSTnoTol), ``ventilation_setpoint`` (VST), ``minimum_outdoor`` (MinOutTemp),
    ``design_day`` and the inputs of the zone ``MaxWindSpeed``, ``MultiplierVOF``, ``MinTempDiffVOF`` and
    ``MaxTempDiffVOF``. With ventilation control 4, also ``automatic``, the opening that the zone needs in each
    timestep (:func:`_automatic_opening`), which the program ApplyAutoOpening_<zone> gives to its windows in place of
    the other two. With ``without_cooling`` True, the programs are those of a zone that nothing cools
    (:func:`accim.sim.ems.programs.programs_without_cooling`), whose windows open above its cooling setpoint too. None
    with a ventilation control that the program of the HVAC mode does not have. With ``decided``, whether the program of
    its zone has the windows open in each timestep, and whether that is known (:func:`_rule_ventilates` and
    :func:`_automatic_ventilates`), in HVAC mode 2 the window is open when it says so; where it is not known, when the
    EMS reports so (``decision``, if the outputs have it: :func:`_opening_decided`), or it is not checked.
    """
    if (hvac_mode, vent_ctrl) not in ((0, vent_ctrl), (1, 0), (1, 1), (2, 0), (2, 1), (2, 2), (2, 3), (2, 4)):
        return None
    operative, outdoor, wind = values['operative'], values['outdoor'], values['wind']
    my_vof = _opening_factor(values)
    with np.errstate(invalid='ignore'):
        # SetWindowOperation_<window>
        calm = wind <= values['MaxWindSpeed']
        if hvac_mode == 0:
            opening = np.zeros(len(operative))
        elif hvac_mode == 1:
            threshold = values['ventilation_setpoint'] if vent_ctrl == 0 else values['cooling_setpoint_no_tolerance']
            ventilates = ((outdoor < operative) & (outdoor > values['minimum_outdoor']) & (operative > threshold)
                          & calm)
            opening = np.where(ventilates, my_vof, 0.0)
        elif decided is not None:
            ventilates, known = decided
            factor = _factor_if_open(vent_ctrl, values)
            opening = np.where(known, np.where(ventilates, factor, 0.0),
                               _opening_decided(values.get('decision'), factor))
        else:
            base = calm & (outdoor > values['minimum_outdoor']) & (outdoor < operative) & (values['occupants'] > 0)
            if not values.get('without_cooling'):
                base = base & (operative < values['cooling_setpoint'])
            if vent_ctrl == 4:
                # ApplyAutoOpening_<zone>: the ventilation setpoint is in the opening, which is 0 below it
                needed = values['automatic']
                opening = np.where(np.isnan(needed), np.nan, np.where(values['hvac_off'] & base, needed, 0.0))
            else:
                ventilates = values['hvac_off'] & base & (operative > values['ventilation_setpoint'])
                opening = np.where(ventilates, 1.0 if vent_ctrl in (0, 1) else my_vof, 0.0)
        opening = np.where(values['design_day'] == 1, 0.0, opening)
    # Not checked without the values of the previous timestep (the first timestep of each environment)
    return np.where(np.isnan(operative), np.nan, opening)


def _equipment_notes(building, kinds: Mapping[str, Tuple[str, bool]], again: str) -> List[str]:
    """The notes of the summary of check 2 about the zones whose programs of mixed mode are not those of their
    equipment, which can or cannot cool them (:func:`accim.sim.hvac.existing.zones_without_cooling`). They are not
    mismatches: the check follows the programs that each zone has, and the models that accim made before 2026-12-29,
    when it had no others for the zones that nothing cools, are right as they are. But nothing else tells of them.

    :param kinds: The name of each zone in the model, and whether its programs are those of a zone that nothing cools,
        by its name in the EMS objects.
    :param again: How to have its programs written again.
    """
    from accim.sim.hvac.existing import zones_without_cooling

    without = set(zones_without_cooling(building, [key for key, _ in kinds.values()]))
    notes = []
    for nothing_cools, text in (
            (True, 'cannot cool them, but their windows close at the cooling setpoint, with the programs of the zones '
                   'that are cooled: accim wrote them before 2026-12-29, or for other equipment'),
            (False, 'can cool them, but their windows open above the cooling setpoint too, with the programs of the '
                    'zones that nothing cools: accim wrote them for other equipment')):
        zones = [repr(zone) for zone, (key, kind) in kinds.items()
                 if (key in without) == nothing_cools and kind != nothing_cools]
        if zones:
            notes.append(f'  Note: the HVAC systems of the zones {", ".join(zones)} {text}. To have those of their '
                         f'equipment, {again}.')
    return notes


def _window_mismatches(building, data: Mapping[str, pd.DataFrame], tolerance: float) -> Tuple[List[dict], List[str]]:
    """Check 2 of :func:`verify_accim_simulation`: the opening factor of each window or door in mixed mode is that of
    its EMS programs, SetMyVOF_<window> and SetWindowOperation_<window>, with the values that they read at the
    beginning of each timestep (measured with simulations of the sample model, 2026-11-13): the operative temperature
    of its zone and what its HVAC system cooled and heated, of the previous timestep; and the outdoor air temperature
    and the wind speed of its zone, its occupants, and the cooling setpoint, the ventilation setpoint and the minimum
    outdoor temperature that the EMS calculates for its zone (their outputs), of the timestep itself. In the outputs
    at timestep frequency; the first timestep of each environment is not checked.

    The outdoor air temperature and the wind speed that the programs read are those of the zone (*Zone Outdoor Air
    Drybulb Temperature* and *Zone Outdoor Air Wind Speed*, at the height of its centroid), which the standard outputs
    lack (``output_type='detailed'`` adds them): without them, those of the site are taken (:data:`_SITE_OUTPUTS`) and
    the summary says so, since a mismatch may then be the difference between them (in the sample model, 0.0016 K and
    a wind speed of 49 % of that of the site).

    :return: The mismatches, and the lines of the summary (none if the model has no windows in mixed mode).
    """
    from accim.sim.ems.auto_opening import AUTOMATIC_OPENING, MIN_OPENING
    from accim.sim.ems.inputs import input_programs, read_inputs
    from accim.sim.ems.mixed_mode_control import CONTROLS, RULE
    from accim.sim.ems.mixed_mode_control import INPUT as CONTROL_INPUT
    from accim.sim.ems.programs import programs_without_cooling
    from accim.sim.outputs import HVAC_READING_OUTPUTS, HVAC_READING_OUTPUTS_EXISTING_HVAC

    windows = _window_names(building)
    if not windows:
        return [], []
    frame = data.get('Timestep')
    if frame is None or frame.empty:
        return [], ['  Not checked: it needs the outputs at timestep frequency, since the EMS opens and closes each '
                    'window with the operative temperature and the HVAC system of the previous timestep.']
    outputs = _Outputs(frame)
    sensors = _ems_sensors(building)
    zone_of_key = {key.upper(): zone for zone, key in _zones_with_accis(building).items()}
    programs = input_programs(building)
    actuators = {str(actuator.Name).upper(): actuator
                 for actuator in building.idfobjects['EnergyManagementSystem:Actuator']}
    try:
        model_inputs = get_accim_args_flattened(building)
    except Exception:  # noqa: BLE001 (a model without the arguments of the ACCIS)
        model_inputs = {}
    mismatches: List[dict] = []
    lines = ['  Timestep outputs']
    site_outputs = mean_outputs = unknown_days = False
    kinds: Dict[str, Tuple[str, bool]] = {}
    modes = {code: name for name, code in CONTROLS.items()}
    decisions_checked, openings_checked = set(), set()

    def sensor_values(name: str) -> Tuple[Optional[np.ndarray], str]:
        """The values of the output that an EMS sensor reads, and what is missing if they are not in the outputs."""
        if name.upper() not in sensors:
            return None, f'the EMS sensor {name}'
        key, variable = sensors[name.upper()]
        values = outputs.get(key, variable)
        return values, ('' if values is not None else f"the output '{variable}' of '{key}'")

    def zone_output(output: str, zone: str) -> Tuple[Optional[np.ndarray], str]:
        """An output of the EMS of a zone (or that of the whole model, in the models of earlier versions of accim)."""
        values = outputs.get('EMS', f'{output}_{zone}')
        if values is None:
            values = outputs.get('EMS', output)
        return values, ('' if values is not None else f"the output '{output}_{zone}'")

    for window in windows:
        temperature, missing = sensor_values(f'{window}_OpT')
        zone = None if temperature is None else zone_of_key.get(sensors[f'{window}_OPT'.upper()][0].upper())
        if temperature is not None and zone is None:
            missing = 'the ACCIS in its zone'
        actuator = actuators.get(f'{window}{_WINDOW_ACTUATOR_SUFFIX}'.upper())
        if not missing and actuator is None:
            missing = f'the EMS actuator {window}{_WINDOW_ACTUATOR_SUFFIX}'
        if missing:
            lines.append(f"  '{window}': not checked, without {missing}.")
            continue
        # The opening factor that EnergyPlus reports: that of the surface of the window (AirflowNetwork), or the
        # value of its ventilation schedule
        component = str(actuator.Actuated_Component_Unique_Name)
        scheduled = 'SCHEDULE' in str(actuator.Actuated_Component_Type).upper()
        variable = 'Schedule Value' if scheduled else 'AFN Surface Venting Window or Door Opening Factor'
        found = outputs.get(component, variable)
        if found is None:
            lines.append(f"  '{window}': not checked, without the output '{variable}' of '{component}'.")
            continue
        # The inputs of its zone (those of the model, in the models of earlier versions of accim). Those of
        # mixed_mode_control are of each zone, and only of the zones that have it: the inputs of the model are those of
        # all its zones together, with which a zone with 'default' would be checked as one with another mode
        inputs = dict(model_inputs)
        own_inputs = read_inputs(programs[zone]) if zone in programs else {}
        inputs.update(own_inputs)
        names = ('HVACmode', 'VentCtrl', 'MaxWindSpeed', 'MultiplierVOF', 'MinTempDiffVOF', 'MaxTempDiffVOF')
        without = [name for name in names if not isinstance(inputs.get(name), (int, float))]
        if without:
            lines.append(f"  '{window}': not checked, without the inputs {', '.join(without)} of its zone.")
            continue
        values: Dict[str, Any] = {name: float(inputs[name]) for name in names[2:]}
        hvac_mode, vent_ctrl = int(inputs['HVACmode']), int(inputs['VentCtrl'])
        # What the programs read, of the previous timestep: the operative temperature of the zone, and what its HVAC
        # system cooled and heated (the VRF systems of accim) or the load that its thermostat asked for (the existing
        # HVAC systems)
        values['operative'] = outputs.previous(temperature)
        # Whether its programs are those of a zone that nothing cools, which are other ones in HVACmode 2
        values['without_cooling'] = hvac_mode == 2 and programs_without_cooling(building, zone)
        absent = []
        from_means = False
        if hvac_mode != 2:
            # Only the program of HVACmode 2 reads whether the HVAC system is off
            values['hvac_off'] = np.ones(len(found), dtype=bool)
        elif f'{window}_CoolCoil'.upper() in sensors and f'{window}_HeatCoil'.upper() in sensors:
            # What the EMS read of the coils in the timestep (the outputs of the EMS that output_type='detailed'
            # adds), or else the means of the previous timestep of the outputs of the coils
            cooling, heating = (zone_output(name, zone)[0] for name in HVAC_READING_OUTPUTS)
            if cooling is None or heating is None:
                cooling, missing_cooling = sensor_values(f'{window}_CoolCoil')
                heating, missing_heating = sensor_values(f'{window}_HeatCoil')
                absent += [text for text in (missing_cooling, missing_heating) if text]
                if not absent:
                    cooling, heating = outputs.previous(cooling), outputs.previous(heating)
                    from_means = True
            if not absent:
                values['hvac_off'] = (cooling == 0) & (heating == 0)
        elif f'{window}_LoadToSetpoint'.upper() in sensors:
            kinds[zone] = sensors[f'{window}_OPT'.upper()][0], values['without_cooling']
            [load] = (zone_output(name, zone)[0] for name in HVAC_READING_OUTPUTS_EXISTING_HVAC)
            if load is None:
                load, missing_load = sensor_values(f'{window}_LoadToSetpoint')
                absent += [missing_load] if missing_load else []
                if not absent:
                    load = outputs.previous(load)
                    from_means = True
            if not absent:
                values['hvac_off'] = load <= 0 if values['without_cooling'] else load == 0
                cooling, heating = np.clip(-load, 0.0, None), np.clip(load, 0.0, None)
        else:
            absent.append(f'the EMS sensors of its HVAC system ({window}_CoolCoil and {window}_HeatCoil, or '
                          f'{window}_LoadToSetpoint)')
        # Of the timestep itself: the outdoor air temperature and the wind speed of the zone (or of the site), the
        # occupants, and the setpoints that the EMS calculates for the zone
        from_site = []
        for name, sensor in (('outdoor', f'{window}_OutT'), ('wind', f'{window}_WindSpeed')):
            found_values, missing_output = sensor_values(sensor)
            if found_values is None and sensor.upper() in sensors and sensors[sensor.upper()][1] in _SITE_OUTPUTS:
                site = _SITE_OUTPUTS[sensors[sensor.upper()][1]]
                found_values = outputs.get('Environment', site)
                if found_values is not None:
                    from_site.append(site)
                    missing_output = ''
                else:
                    missing_output += f" (or '{site}')"
            values[name] = found_values
            absent += [missing_output] if missing_output else []
        occupants, missing_occupants = zone_output('People Occupant Count', zone)
        if occupants is None:
            occupants, missing_occupants = sensor_values(f'{window}_Occ_count')
        values['occupants'] = occupants
        absent += [missing_occupants] if missing_occupants else []
        for name, output in (('cooling_setpoint', 'Adaptive Cooling Setpoint Temperature'),
                             ('cooling_setpoint_no_tolerance', 'Adaptive Cooling Setpoint Temperature_No Tolerance'),
                             ('ventilation_setpoint', 'Ventilation Setpoint Temperature'),
                             ('minimum_outdoor', 'Minimum Outdoor Temperature for ventilation')):
            values[name], missing_output = zone_output(output, zone)
            absent += [missing_output] if missing_output else []
        # The design days, on which the windows stay closed: none in the run period, without the output of their
        # schedule
        design_day = sensor_values('DesignDay')[0]
        values['design_day'] = np.zeros(len(found)) if design_day is None else design_day
        unknown_days = unknown_days or (design_day is None and _has_design_days_in_run_period(building))
        # What decides when the windows open in its zone in HVAC mode 2 (accim.sim.ems.mixed_mode_control): what its
        # program reads besides, and its inputs
        control = modes.get(own_inputs.get(CONTROL_INPUT, 0)) if hvac_mode == 2 else None
        automatic = hvac_mode == 2 and vent_ctrl == AUTOMATIC_OPENING
        state = None
        if control == RULE or automatic:
            values['heating_setpoint'], missing_output = zone_output('Adaptive Heating Setpoint Temperature', zone)
            absent += [missing_output] if missing_output else []
            # The mean radiant temperature of the timestep, and the air temperature of the previous one: what the EMS
            # read, or else the outputs that its sensors read
            for name, output, sensor in (('radiant', 'Mean Radiant Temperature Read by the EMS', 'RadT'),
                                         ('air', 'Air Temperature Read by the EMS', 'AirT')):
                if name == 'air' and (control != RULE or automatic):
                    continue
                values[name], _ = zone_output(output, zone)
                if values[name] is None:
                    values[name], missing_output = sensor_values(f'{zone}_{sensor}')
                    absent += [missing_output] if missing_output else []
                    if name == 'air' and not missing_output:
                        values[name] = outputs.previous(values[name])
        was_open, reported_opening = np.nan_to_num(outputs.previous(found)) > 0, None
        if automatic:
            reported_opening, missing_output = zone_output('Automatic Opening Factor', zone)
            absent += [missing_output] if missing_output else []
            read = [('heat', 'Automatic Opening Heat to Remove'), ('full', 'Automatic Opening Heat Fully Open')]
            if control == RULE:
                read.append(('if_open', 'Operative Temperature with the Windows Open'))
            for name, output in read:
                values[name], missing_output = zone_output(output, zone)
                absent += [missing_output] if missing_output else []
            if not absent:
                values['automatic'] = _automatic_opening(values, was_open)
        if control == RULE and not absent:
            with np.errstate(invalid='ignore'):
                calm = values['wind'] <= values['MaxWindSpeed']
            cooling, heating = np.nan_to_num(cooling), np.nan_to_num(heating)
            if automatic:
                state = _automatic_ventilates(values, calm, was_open, heating)
            else:
                state = _rule_ventilates(values, calm, dict(cooled=cooling, heated=heating, found=found,
                                                            factor=_factor_if_open(vent_ctrl, values)))
        if absent:
            lines.append(f"  '{window}': not checked, without {', '.join(absent)} at timestep frequency.")
            continue
        values['decision'] = None if state is None else outputs.get('EMS', f'{_WINDOW_DECISION[0]}_{zone}')
        expected = _window_opening(hvac_mode, vent_ctrl, values, None if state is None else state[:2])
        if expected is None:
            lines.append(f"  '{window}': not checked, with HVACmode {hvac_mode} and VentCtrl {vent_ctrl}.")
            continue
        site_outputs = site_outputs or bool(from_site)
        mean_outputs = mean_outputs or from_means
        # (the openings of the automatic opening are as small as MIN_OPENING)
        opening_tolerance = min(tolerance, MIN_OPENING / 10) if automatic else tolerance
        if automatic and zone not in openings_checked:
            # The opening that the EMS reports of the zone, once for all of its windows
            openings_checked.add(zone)
            rows, line = _mismatch_rows(outputs.timestamps, reported_opening, values['automatic'], zone,
                                        'Check2_AutomaticOpening', 'the opening factor that it needs',
                                        opening_tolerance)
            mismatches.extend(rows)
            lines.append(line)
        description = 'its opening factor against that of its EMS programs'
        if values['without_cooling']:
            description += ', those of a zone that nothing cools'
        difference = np.abs(found - expected)
        checked = np.isfinite(difference)
        if not checked.any():
            # Nothing to compare: with 'rule', the state that the warm-up days left may matter in every timestep of a
            # short run
            reason = (f"the state of its zone with mixed_mode_control='{control}' (which the warm-up days leave) is not "
                      f'known in any timestep of the outputs'
                      if state is not None else 'without two timesteps in a row in the outputs')
            lines.append(f"  '{window}': not checked, {reason}.")
            continue
        bad = np.flatnonzero(checked & (np.where(checked, difference, 0) > opening_tolerance))
        for position in bad:
            read = (f"operative temperature of the previous timestep {values['operative'][position]:.2f} °C, cooling "
                    f"setpoint {values['cooling_setpoint'][position]:.2f} °C, ventilation setpoint "
                    f"{values['ventilation_setpoint'][position]:.2f} °C, outdoor air {values['outdoor'][position]:.2f}"
                    f" °C (minimum {values['minimum_outdoor'][position]:.2f} °C), wind speed "
                    f"{values['wind'][position]:.2f} m/s (maximum {values['MaxWindSpeed']:g} m/s), occupants "
                    f"{values['occupants'][position]:g}, HVAC system "
                    f"{'off' if values['hvac_off'][position] else 'on'} in the previous timestep")
            mismatches.append({
                'timestep': outputs.timestamps[position],
                'zone_or_window': window,
                'check': 'Check2_OpeningFactor',
                'description': (f'The opening factor of {window} is {found[position]:.6f} instead of '
                                f'{expected[position]:.6f}, that of its EMS programs ({read})'),
                'value_found': round(float(found[position]), 6),
                'value_expected': round(float(expected[position]), 6),
            })
        if state is not None:
            description += f", with mixed_mode_control='{control}' in its zone"
        lines.append(f"  '{window}' Check2_OpeningFactor ({description}): {len(bad)} mismatch(es) in "
                     f"{int(checked.sum())} timesteps; open in {int((found > 0).sum())}")
        if state is not None and zone not in decisions_checked:
            # What the EMS reports of the decision of the zone, once for all of its windows
            decisions_checked.add(zone)
            output, check, what = _WINDOW_DECISION
            if values['decision'] is None:
                lines.append(f"  '{zone}' {check}: not checked, without the output '{output}_{zone}' at timestep "
                             f"frequency.")
                continue
            rows, line = _mismatch_rows(outputs.timestamps, values['decision'],
                                        np.where(state[1], state[2], np.nan), zone, check, what, tolerance)
            mismatches.extend(rows)
            lines.append(line)
    notes = _equipment_notes(building, kinds, 'add the ACCIS to the model again') if kinds else []
    if site_outputs:
        notes.append("  Note: the outputs lack the outdoor air temperature and the wind speed of the zones of the "
                     "windows, which their programs read ('Zone Outdoor Air Drybulb Temperature' and 'Zone Outdoor "
                     "Air Wind Speed', which output_type='detailed' adds): those of the site are taken instead, so "
                     "a mismatch may be the difference between them.")
    if mean_outputs:
        notes.append("  Note: the outputs lack what the EMS read of the HVAC system of the zones of the windows (the "
                     "outputs of the EMS '... Read by the EMS_<zone>', which output_type='detailed' adds): whether "
                     "it was off is taken from the outputs of the previous timestep, which are its means, so a "
                     "window that the EMS opened after a timestep in which a coil worked in a part of it only is "
                     "reported as a mismatch.")
    if unknown_days:
        notes.append("  Note: the model has design days in its run period (RunPeriodControl:SpecialDays), on which the "
                     "windows stay closed, and the outputs lack the 'Schedule Value' of 'ACCIS Design Days': an "
                     "opening that the programs would give on them otherwise is reported as a mismatch.")
    lines[1:1] = notes
    return mismatches, lines


#: What the EMS reports of the rule of a zone: the output, its check, and what it is
_WINDOW_DECISION = ('Window Decision', 'Check2_WindowDecision', 'the decision of the rule of its windows (0 to 6)')


def _has_design_days_in_run_period(building) -> bool:
    """True if the model has RunPeriodControl:SpecialDays objects of the types of the design days, on which the EMS
    closes the windows and gives the zones their setpoints, whether they are occupied or not."""
    return any(str(days.Special_Day_Type).strip().upper() in ('SUMMERDESIGNDAY', 'WINTERDESIGNDAY')
               for days in building.idfobjects['RunPeriodControl:SpecialDays'])


def _hvac_off_mismatches(building, data: Mapping[str, pd.DataFrame], tolerance: float) -> Tuple[List[dict], List[str]]:
    """Check 2 of :func:`verify_accim_simulation` for the zones of the ACCIS that neither heat nor cool while their
    windows are open: those with the option ``hvac_off_with_windows_open`` (:mod:`accim.sim.ems.hvac_off`; the input
    ``HVACoffVent`` = 1 in HVAC mode 2, with their program ApplyHVACoff_<zone>), and those with
    ``mixed_mode_control='rule'`` (:mod:`accim.sim.ems.mixed_mode_control`), whose program always does it. In every
    timestep in which one of their windows has an opening, the schedules of the setpoints of their thermostat (``AHST_Sch_<zone>`` and ``ACST_Sch_<zone>``) have -100 and 100 °C
    (``Check2_NoSetpoints``) and their HVAC system neither heats nor cools (``Check2_CoilsOff``): what the EMS read of
    it at the beginning of the next timestep (the outputs ``... Read by the EMS_<zone>``, which
    ``output_type='detailed'`` adds) is 0 or, without them, the outputs that the EMS sensors of its coils read
    (``<zone>_CoolCoil`` and ``<zone>_HeatCoil``) are 0 in the timestep, which are its means. With the existing HVAC
    systems, what the EMS reads is the load to the setpoints of the thermostat, that is, what it asks of the system:
    the equipment that does not follow the thermostat (which the option does not stop) is not seen by this check. In
    the timesteps in which all of its windows are closed, those schedules have the setpoints that the EMS calculates
    for the zone (its outputs ``Adaptive Heating Setpoint Temperature_<zone>`` and ``Adaptive Cooling Setpoint
    Temperature_<zone>``) while it is occupied, and -100 and 100 °C while it is not (``Check2_SetpointsBack``, since
    2026-12-26). On the design days, which the run period has if the model has RunPeriodControl:SpecialDays objects of
    their types, the setpoints are those of the zone, occupied or not: without the output of their schedule, the
    timesteps without occupants of such a model are not compared, and the line of the summary says so. In the outputs
    at timestep frequency: without them, check 2 says so for the windows (:func:`_window_mismatches`).

    A zone with one of them and a thermal comfort (Fanger) thermostat, which controls it with setpoints of the PMV and
    does not follow those schedules (:func:`accim.sim.ems.thermal_comfort_zones.zones_with_thermostats`): every timestep
    with a window open in which that thermostat controls the zone is a mismatch of ``Check2_NoSetpoints``, whatever the
    schedules have. It controls it while its control type schedule is not 0: in the timesteps in which the outputs have
    that schedule at 0, the schedules of the setpoints are compared as in any zone, and without its values in the
    outputs it is taken to control the zone in all of them (the line of the summary says so). accim refuses them in such
    a zone since 2026-12-26, so the model was written by hand, or by accim before that day.

    :return: The mismatches, and the lines of the summary (none if no zone of the model has any of them).
    """
    from accim.sim.ems.hvac_off import INPUT, PROGRAM_PREFIX, _zones_with_option
    from accim.sim.ems.mixed_mode_control import RULE, zones_with_control
    from accim.sim.ems.programs import zone_windows
    from accim.sim.ems.window_rule import PROGRAM_PREFIX as RULE_PREFIX
    from accim.sim.ems.thermal_comfort_zones import (THERMAL_COMFORT_THERMOSTAT, control_type_schedule,
                                                     zones_with_thermostats)
    from accim.sim.outputs import HVAC_READING_OUTPUTS, HVAC_READING_OUTPUTS_EXISTING_HVAC

    def number(value: Any) -> Optional[float]:
        return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None

    with_program = {zone: inputs for zone, inputs in _zones_with_option(building).items()
                    if number(inputs.get(INPUT)) == 1}
    of_the_rule = zones_with_control(building, RULE)
    zones = [zone for zone, inputs in {**with_program, **of_the_rule}.items() if number(inputs.get('HVACmode')) == 2
             and building.getobject('EnergyManagementSystem:Program',
                                    (RULE_PREFIX if zone in of_the_rule else PROGRAM_PREFIX) + zone) is not None]
    with_thermostats = zones_with_thermostats(building, zones) if zones else {}
    frame = data.get('Timestep')
    if not zones or frame is None or frame.empty:
        return [], []
    outputs = _Outputs(frame)
    sensors = _ems_sensors(building)
    actuators = {str(actuator.Name).upper(): actuator
                 for actuator in building.idfobjects['EnergyManagementSystem:Actuator']}
    # The design days of the run period (RunPeriodControl:SpecialDays), on which the EMS gives the setpoints to the
    # zones without occupants too
    reported_days = outputs.get(*sensors['DESIGNDAY']) if 'DESIGNDAY' in sensors else None
    on_design_day = np.zeros(len(outputs.timestamps), dtype=bool) if reported_days is None else reported_days == 1
    unknown_days = reported_days is None and _has_design_days_in_run_period(building)

    def opening(zone: str) -> Tuple[Optional[np.ndarray], List[str]]:
        """The timesteps in which a window of the zone has an opening: that of its surface (AirflowNetwork), or the
        value of its ventilation schedule, as in the check of each window; and what the outputs lack for it."""
        opened, missing = None, []
        for window in zone_windows(building, zone):
            actuator = actuators.get(f'{window}{_WINDOW_ACTUATOR_SUFFIX}'.upper())
            if actuator is None:
                missing.append(f'the EMS actuator {window}{_WINDOW_ACTUATOR_SUFFIX}')
                continue
            component = str(actuator.Actuated_Component_Unique_Name)
            scheduled = 'SCHEDULE' in str(actuator.Actuated_Component_Type).upper()
            variable = 'Schedule Value' if scheduled else 'AFN Surface Venting Window or Door Opening Factor'
            reported = outputs.get(component, variable)
            if reported is None:
                missing.append(f"the output '{variable}' of '{component}'")
                continue
            with np.errstate(invalid='ignore'):
                opened = (reported > 0) if opened is None else (opened | (reported > 0))
        return opened, missing

    def fanger(zone: str, opened: np.ndarray, schedules: str, gives: str) -> np.ndarray:
        """Report the timesteps with a window open in which a thermal comfort thermostat controls the zone, and return
        them: all of them, unless the outputs have the control type schedules of its thermostats, which are 0 while
        they do not control it."""
        names = with_thermostats.get(zone, [])
        if not names:
            return np.zeros(len(opened), dtype=bool)
        controls, known = np.zeros(len(opened), dtype=bool), True
        for name in names:
            thermostat = building.getobject(THERMAL_COMFORT_THERMOSTAT, name)
            values = None if thermostat is None else outputs.get(control_type_schedule(thermostat), 'Schedule Value')
            if values is None:
                known = False
                break
            with np.errstate(invalid='ignore'):
                controls |= values != 0
        if not known:
            controls = np.ones(len(opened), dtype=bool)
        found = opened & controls
        what = (f"its thermostat while one of its windows has an opening: the thermal comfort (Fanger) thermostat "
                f"'{names[0]}' controls the zone with setpoints of the PMV, and does not follow {schedules}, to which "
                f"{gives}")
        mismatches.extend({
            'timestep': outputs.timestamps[position],
            'zone_or_window': zone,
            'check': 'Check2_NoSetpoints',
            'description': what,
            'value_found': float('nan'),
            'value_expected': float('nan'),
        } for position in np.flatnonzero(found))
        note = '' if known else ('; its control type schedule is not in the outputs at timestep frequency, and is '
                                 'taken as other than 0 in all of them')
        lines.append(f"  '{zone}' Check2_NoSetpoints ({what}): {int(found.sum())} mismatch(es) in {int(opened.sum())} "
                     f"timesteps{note}")
        return found

    mismatches: List[dict] = []
    lines: List[str] = []
    lines.append("  Timestep outputs (the zones that neither heat nor cool with their windows open: those with "
                 "hvac_off_with_windows_open or with mixed_mode_control='rule')")
    for zone in zones:
        opened, missing = opening(zone)
        if missing or opened is None:
            lines.append(f"  '{zone}': not checked, without {', '.join(missing) or 'windows that accim opens'} at "
                         f"timestep frequency.")
            continue
        count = int(opened.sum())
        # A zone that a thermal comfort (Fanger) thermostat controls: the schedules get -100 and 100 °C and nothing
        # follows them, so its thermostat has its setpoints, those of the PMV, in the timesteps with a window open
        # (until 2026-12-26 this check passed them, by the values of the schedules; accim refuses the option in such a
        # zone since that day, so the model is one written by hand, or by accim before it)
        controlled = fanger(zone, opened, f'the schedules AHST_Sch_{zone} and ACST_Sch_{zone}',
                            'the EMS gives -100 and 100 °C')
        compared = opened & ~controlled
        # No setpoints in the others: those of a zone without occupants
        for schedule, none, side in ((f'AHST_Sch_{zone}', -100.0, 'heating'), (f'ACST_Sch_{zone}', 100.0, 'cooling')):
            if controlled.any() and not compared.any():
                break
            reported = outputs.get(schedule, 'Schedule Value')
            if reported is None:
                lines.append(f"  '{zone}' Check2_NoSetpoints: not checked, without the output 'Schedule Value' of "
                             f"'{schedule}' at timestep frequency (the {side} setpoint of its thermostat).")
                continue
            rows, line = _mismatch_rows(outputs.timestamps, reported, np.where(compared, none, np.nan), zone,
                                        'Check2_NoSetpoints',
                                        f'the {side} setpoint of its thermostat (°C) while one of its windows has an '
                                        f'opening', tolerance)
            mismatches.extend(rows)
            lines.append(line)
        # Its setpoints back in the timesteps with all of its windows closed: those that the EMS calculates for the
        # zone while it is occupied, and none while it is not (ApplyAST_<zone> gives it neither), but on the design days
        occupants = outputs.get('EMS', f'People Occupant Count_{zone}')
        if occupants is None and f'Occ_count_{zone}'.upper() in sensors:
            occupants = outputs.get(*sensors[f'Occ_count_{zone}'.upper()])
        for schedule, none, side in ((f'AHST_Sch_{zone}', -100.0, 'Heating'), (f'ACST_Sch_{zone}', 100.0, 'Cooling')):
            output = f'Adaptive {side} Setpoint Temperature_{zone}'
            reported, setpoint = outputs.get(schedule, 'Schedule Value'), outputs.get('EMS', output)
            absent = [name for name, values in ((f"'Schedule Value' of '{schedule}'", reported), (f"'{output}'", setpoint),
                                                (f"'People Occupant Count_{zone}'", occupants)) if values is None]
            if absent:
                lines.append(f"  '{zone}' Check2_SetpointsBack: not checked, without the output {', '.join(absent)} at "
                             f"timestep frequency (the {side.lower()} setpoint of its thermostat).")
                continue
            given = np.where((occupants > 0) | on_design_day, setpoint, np.nan if unknown_days else none)
            rows, line = _mismatch_rows(outputs.timestamps, reported, np.where(opened, np.nan, given), zone,
                                        'Check2_SetpointsBack',
                                        f'the {side.lower()} setpoint of its thermostat (°C) with all of its windows '
                                        f'closed, against that of its comfort standard while it is occupied and none '
                                        f'({none:g}) while it is not', tolerance)
            mismatches.extend(rows)
            lines.append(line + ("; without the output 'Schedule Value' of 'ACCIS Design Days', those without occupants "
                                 "are not compared: the model has design days in its run period "
                                 "(RunPeriodControl:SpecialDays)" if unknown_days else ''))
        # Neither heating nor cooling with a window open: what the EMS read of the HVAC system at the beginning of the
        # next timestep (that of the first timestep of an environment is of its warm-up days), or else the means of the
        # timestep of the outputs that the sensors of its coils read
        readings = [outputs.get('EMS', f'{name}_{zone}') for name in HVAC_READING_OUTPUTS]
        load = [outputs.get('EMS', f'{name}_{zone}') for name in HVAC_READING_OUTPUTS_EXISTING_HVAC][0]
        if all(reading is not None for reading in readings) or load is not None:
            after = np.abs(load) if load is not None else readings[0] + readings[1]
            after = np.r_[after[1:], np.nan]
            after[np.r_[outputs.starts[1:], True]] = np.nan
            what = ('the load to the setpoints of its thermostat' if load is not None else 'the rates of its coils')
            rows, line = _mismatch_rows(outputs.timestamps, np.where(opened, after, np.nan),
                                        np.where(opened, 0.0, np.nan), zone, 'Check2_CoilsOff',
                                        f'{what} (W) that the EMS read after each timestep in which one of its '
                                        f'windows has an opening', tolerance)
            mismatches.extend(rows)
            lines.append(f'{line}; open in {count}' + (_LOAD_NOTE if load is not None else ''))
            continue
        rates = [outputs.get(*sensors[f'{zone}_{sensor}'.upper()]) for sensor in ('CoolCoil', 'HeatCoil')
                 if f'{zone}_{sensor}'.upper() in sensors]
        if len(rates) == 2 and all(rate is not None for rate in rates):
            rows, line = _mismatch_rows(outputs.timestamps, np.where(opened, rates[0] + rates[1], np.nan),
                                        np.where(opened, 0.0, np.nan), zone, 'Check2_CoilsOff',
                                        'the rates of its coils (W) while one of its windows has an opening', tolerance)
            mismatches.extend(rows)
            lines.append(f'{line}; open in {count}')
        else:
            lines.append(f"  '{zone}' Check2_CoilsOff: not checked, without what the EMS read of its HVAC system (the "
                         f"outputs '... Read by the EMS_{zone}', which output_type='detailed' adds) and without the "
                         f"outputs of its coils at timestep frequency.")
    return mismatches, lines


def _pmv_mixed_mode_opening(values: Mapping[str, Any], inputs: Mapping[str, float],
                            starts: Optional[np.ndarray] = None
                            ) -> Tuple[np.ndarray, np.ndarray, Optional[np.ndarray]]:
    """The opening factor that the program ``apply_mixed_mode_<zone>`` of a zone gives to its windows in each timestep
    (:func:`accim.sim.pmv_mixed_mode.program_lines`), from the values that it reads: ``index`` (the index of the
    zone), ``low`` and ``high`` (the heating and cooling setpoints of the index, with their tolerances),
    ``operative``, ``outdoor`` and ``wind`` (the operative temperature of the zone, and the outdoor air temperature
    and the wind speed at it), ``hvac_off`` (whether its HVAC system neither heated nor cooled in the previous
    timestep), ``occupied``, ``design_day`` and ``without_cooling`` (whether its program is that of a zone that nothing
    cools: :func:`accim.sim.pmv_mixed_mode.program_without_cooling`); and from its inputs, by argument.

    With ``mixed_mode_control='rule'`` (its code, 1, in the inputs), also from ``cooled`` and ``heated`` (what its HVAC
    system cooled and heated in the previous timestep), ``air`` and ``radiant`` (the temperature of its air and its mean
    radiant temperature), ``low_temperature``, ``high_temperature`` and ``ventilation_temperature`` (its setpoints as
    operative temperatures) and ``found`` (the opening factor that the EMS reports): the timesteps are taken one after
    the other, as in a zone of the ACCIS (:func:`_rule_ventilates`; ``starts``: the first timestep of each environment).
    Where the state of the rule is not known, the opening is that of ``decision``, the decision that the EMS reports
    (:func:`_opening_decided`), or NaN without it.

    With the automatic opening (``ventilation_control`` 4 in the inputs), also from ``automatic`` (the opening that the
    zone needs: :func:`_automatic_opening`; NaN in the first timestep of each environment) and, with 'rule', from
    ``was_open`` (whether the windows were open in the previous timestep), ``just_open`` (:func:`_just_open`) and
    ``if_open`` (the operative temperature that the EMS expects with it), without ``air`` and ``found``
    (:func:`_automatic_ventilates`).

    :return: The opening factor, the ventilation setpoint of the index, and the decision of the rule (None with
        'default').
    """
    from accim.sim.ems.auto_opening import AUTOMATIC_OPENING
    from accim.sim.ems.mixed_mode_control import CONTROLS, RULE

    automatic = inputs.get('ventilation_control') == AUTOMATIC_OPENING

    with np.errstate(invalid='ignore', divide='ignore'):
        # The setpoints that the thermostat follows: neutral at most, as apply_<index>_<zone> gives them
        low, high = np.minimum(values['low'], 0.0), np.maximum(values['high'], 0.0)
        ventilation_setpoint = (low + high) / 2 + inputs['ventilation_setpoint_offset']
        cooler = values['operative'] - values['outdoor']
        widest, narrowest = inputs['opening_factor_max_temp_diff'], inputs['opening_factor_min_temp_diff']
        minimum = inputs['min_opening_factor']
        span = widest - narrowest if widest > narrowest else 1.0
        factor = np.where(cooler >= widest, minimum,
                          np.where(cooler > narrowest, 1 - (1 - minimum) * (cooler - narrowest) / span, 1.0))
        calm = values['wind'] <= inputs['max_wind_speed']
        on = (values['occupied'] > 0) & (values['design_day'] != 1) & (inputs['mixed_mode'] == 1)
        if automatic:
            factor = values['automatic']
        if inputs.get('mixed_mode_control', 0) != CONTROLS[RULE]:
            outdoor_allows = (cooler > 0) & (values['outdoor'] > inputs['min_outdoor_temp']) & calm
            # (the ventilation setpoint is in the automatic opening, which is 0 if the zone needs none)
            above = factor > 0 if automatic else values['index'] > ventilation_setpoint
            ventilates = values['hvac_off'] & outdoor_allows & above & on
            if not values.get('without_cooling'):
                ventilates = ventilates & (values['index'] < high)
            opening = np.where(np.isnan(factor), np.nan, np.where(ventilates, factor, 0.0))
            return opening, ventilation_setpoint, None
        count = len(cooler)
        read = {
            # NaN in the first timestep of each environment, whose state the warm-up days left
            'operative': np.where(starts, np.nan, values['operative']), 'outdoor': values['outdoor'],
            'radiant': values['radiant'], 'heating_setpoint': values['low_temperature'],
            'cooling_setpoint': values['high_temperature'], 'ventilation_setpoint': values['ventilation_temperature'],
            'minimum_outdoor': np.full(count, float(inputs['min_outdoor_temp'])),
            'occupants': np.where(on, 1.0, 0.0), 'design_day': np.zeros(count),
            'without_cooling': values.get('without_cooling', False),
        }
        cooled, heated = np.nan_to_num(values['cooled']), np.nan_to_num(values['heated'])
        if automatic:
            read.update(automatic=factor, if_open=values['if_open'], just_open=values['just_open'])
            ventilates, known, reasons = _automatic_ventilates(read, calm, values['was_open'], heated)
        else:
            read['air'] = values['air']
            ventilates, known, reasons = _rule_ventilates(
                read, calm, dict(cooled=cooled, heated=heated, found=values['found'], factor=factor))
        opening = np.where(ventilates, factor, 0.0)
        decided = _opening_decided(values.get('decision'), factor)
    return np.where(known, opening, decided), ventilation_setpoint, np.where(known, reasons, np.nan)


def _pmv_setpoint_temperatures(values: Mapping[str, Any], ventilation_setpoint: np.ndarray, starts: np.ndarray
                               ) -> Tuple[np.ndarray, Dict[str, np.ndarray]]:
    """What the program ``apply_mixed_mode_<zone>`` of a zone with ``mixed_mode_control='rule'``, or with the automatic
    opening, calculates of the setpoints of its index before them, from the values of :func:`_pmv_mixed_mode_opening`,
    ``growth`` (what the index grows for each kelvin, as the EMS reports it), ``thermostat`` (the heating and cooling
    setpoints of the air temperature that its thermostat followed in each timestep, or None) and, in the models of
    EnergyPlus before 9.6, ``of_index`` (the operative temperature with which the index was calculated:
    :func:`accim.sim.pmv_mixed_mode.program_with_older_air`).

    :return: What the index grows for each kelvin, in the timesteps in which it is measured (nan in the others): if the
        thermostat had the setpoints in the previous timestep; and the three setpoints as operative temperatures (in a
        zone that nothing cools, the heating one is that of its thermostat after those timesteps).
    """
    low, high = np.minimum(values['low'], 0.0), np.maximum(values['high'], 0.0)
    of_index = values.get('of_index', values['operative'])
    with np.errstate(invalid='ignore', divide='ignore'):
        temperatures = {name: of_index + (level - values['index']) / values['growth']
                        for name, level in (('low_temperature', low), ('high_temperature', high),
                                            ('ventilation_temperature', ventilation_setpoint))}
        growth = np.full(len(low), np.nan)
        if values['thermostat'] is not None:
            heating, cooling = values['thermostat']
            had = (values['found'] == 0) & (values['occupied'] > 0) & (high > low) & (cooling > heating)
            measured = np.where(had, 2 * (high - low) / (cooling - heating), np.nan)
            growth[1:] = measured[:-1]
            growth[starts] = np.nan
        if values.get('without_cooling'):
            # Its program takes the heating setpoint from the thermostat, if it had the setpoints in the previous
            # timestep (nan without what it followed, and in the first timestep of an environment)
            had = np.r_[True, ((values['found'] == 0) & (values['occupied'] > 0) & (high > low))[:-1]] | starts
            heating = np.full(len(low), np.nan)
            if values['thermostat'] is not None:
                heating[1:] = values['thermostat'][0][:-1]
                heating[starts] = np.nan
            temperatures['low_temperature'] = np.where(had, (heating + values['radiant']) / 2,
                                                       temperatures['low_temperature'])
    return growth, temperatures


def _pmv_window_mismatches(building, data: Mapping[str, pd.DataFrame],
                           tolerance: float) -> Tuple[List[dict], List[str]]:
    """Check 2 of :func:`verify_accim_simulation` for the mixed mode of the setpoints based on the PMV
    (:mod:`accim.sim.pmv_mixed_mode`): in each zone that has it, the ventilation setpoint of the index and the opening
    factor that the EMS gives to its windows are those of its program ``apply_mixed_mode_<zone>`` with the values that
    the EMS reports for the timestep (the index of the zone and its setpoints, and what it read: the outputs
    ``... Read by the EMS_<zone>``); each window has that opening factor (``Check2_OpeningFactor``); with
    ``mixed_mode_control='rule'`` and with the automatic opening, what the index grows for each kelvin and its setpoints
    as operative temperatures are those of that program too (``Check2_IndexGrowth`` and
    ``Check2_SetpointTemperatures``), and so are the decision of the rule (``Check2_WindowDecision``) and the opening
    that the zone needs (``Check2_AutomaticOpening``), and where the decision may not be known, until the first opening
    of an environment, the opening factor is that of the decision that the EMS reports; while its windows have an
    opening, the schedules of the PMV
    setpoints of its thermostat have -100 and 100, and so have its air temperature setpoints (°C), which are its own in
    the other timesteps (``Check2_NoSetpoints``); and its HVAC system neither heats nor cools in the timesteps with an
    opening: what the EMS read of its coils (or the load to the setpoints of its thermostat) at the beginning of the
    next timestep is 0 (and, if the outputs have them, the rates of its coils: ``Check2_CoilsOff``). In the outputs at
    timestep frequency.

    :return: The mismatches, and the lines of the summary (none if the model has no zone in this mixed mode).
    """
    from accim.sim import pmv_mixed_mode as mm
    from accim.sim.ems.auto_opening import AUTOMATIC_OPENING, MIN_OPENING
    from accim.sim.ems.mixed_mode_control import RULE

    zones = mm.mixed_mode_zones(building)
    if not zones:
        return [], []
    frame = data.get('Timestep')
    if frame is None or frame.empty:
        return [], ['  Not checked: the mixed mode of the setpoints based on the PMV needs the outputs at timestep '
                    'frequency (add \'timestep\' to the output_frequencies of the setpoints).']
    outputs = _Outputs(frame)
    sensors = _ems_sensors(building)
    index_names = mm._index_zones(building)
    programs = {str(program.Name).upper(): program for program in building.idfobjects['EnergyManagementSystem:Program']}
    actuators = {str(actuator.Name).upper(): actuator
                 for actuator in building.idfobjects['EnergyManagementSystem:Actuator']}
    count = len(outputs.timestamps)
    mismatches: List[dict] = []
    lines = ['  Timestep outputs (the mixed mode of the setpoints based on the PMV)']
    kinds: Dict[str, Tuple[str, bool]] = {}
    for zone, given in zones.items():
        name = index_names[zone]
        inputs = {item.argument: float(given[item.argument]) for item in mm.INPUTS if item.argument in given}
        rule, automatic = mm._control(given) == RULE, mm._automatic(given)
        load = f'LoadToSetpoint_{zone}'.upper() in sensors
        without_cooling = mm.program_without_cooling(building, zone)
        wanted = {'index': f'{name}_{zone}', 'low': f'{name} Heating Setpoint_{zone}',
                  'high': f'{name} Cooling Setpoint_{zone}',
                  'operative': f'Operative Temperature Read by the EMS_{zone}',
                  'outdoor': f'Outdoor Air Temperature Read by the EMS_{zone}',
                  'wind': f'Wind Speed Read by the EMS_{zone}', 'occupied': f'Occupied hours_{zone}',
                  'reported_setpoint': f'{name} Ventilation Setpoint_{zone}',
                  'found': f'Window Opening Factor_{zone}'}
        if load:
            wanted['load'] = f'Load to Setpoint Read by the EMS_{zone}'
        else:
            wanted.update(cooling=f'Cooling Coil Rate Read by the EMS_{zone}',
                          heating=f'Heating Coil Rate Read by the EMS_{zone}')
        if rule or automatic:
            wanted.update(radiant=f'Mean Radiant Temperature Read by the EMS_{zone}',
                          low_temperature=f'Heating Setpoint as an Operative Temperature_{zone}',
                          high_temperature=f'Cooling Setpoint as an Operative Temperature_{zone}',
                          ventilation_temperature=f'Ventilation Setpoint as an Operative Temperature_{zone}',
                          growth=f'Growth of the Index per Kelvin_{zone}')
            if mm.program_with_older_air(building, zone):
                wanted['of_index'] = f'Operative Temperature of the Index_{zone}'
        if rule:
            wanted['decision'] = f'Window Decision_{zone}'
            wanted.update({'if_open': f'Operative Temperature with the Windows Open_{zone}'} if automatic
                          else {'air': f'Air Temperature Read by the EMS_{zone}'})
        if automatic:
            wanted.update(reported_opening=f'Automatic Opening Factor_{zone}',
                          heat=f'Automatic Opening Heat to Remove_{zone}',
                          full=f'Automatic Opening Heat Fully Open_{zone}')
        if without_cooling and name == 'aPMV':
            wanted['coefficient'] = f'Adaptive Coefficient_{zone}'
        values: Dict[str, Any] = {key: outputs.get('EMS', output) for key, output in wanted.items()}
        absent = [f"'{wanted[key]}'" for key, found in values.items() if found is None]
        if absent:
            lines.append(f"  '{zone}': not checked, without the outputs {', '.join(absent)} at timestep frequency.")
            continue
        values['without_cooling'] = without_cooling
        if 'coefficient' in values:
            # An aPMV beyond its scale, with the sign of the opposite sensation, as the program of the zone takes it
            beyond = values['coefficient'] * values['index'] > 1
            values['index'] = np.where(beyond, -values['index'], values['index'])
        if load:
            values['hvac_off'] = values['load'] <= 0 if without_cooling else values['load'] == 0
            values['cooled'] = np.clip(-values['load'], 0.0, None)
            values['heated'] = np.clip(values['load'], 0.0, None)
        else:
            values['hvac_off'] = (values['cooling'] == 0) & (values['heating'] == 0)
            values['cooled'], values['heated'] = values['cooling'], values['heating']
        # The design days, on which the windows stay closed: none in the run period, without the output of their
        # schedule
        design_day = None
        design_day_sensor = mm._design_day_sensor_name(building)
        if design_day_sensor is not None:
            design_day = outputs.get(*sensors[design_day_sensor.upper()])
        values['design_day'] = np.zeros(count) if design_day is None else design_day
        if automatic:
            # (not known in the first timestep of each environment, without what the windows did in the previous one)
            values['was_open'] = np.nan_to_num(outputs.previous(values['found'])) > 0
            values['just_open'] = _just_open(values['found'], outputs.starts,
                                             1 / (_timesteps_per_hour(building, outputs) or 6))
            values['automatic'] = _automatic_opening(
                {'operative': np.where(outputs.starts, np.nan, values['operative']), 'heat': values['heat'],
                 'full': values['full'], 'ventilation_setpoint': values['ventilation_temperature']},
                values['was_open'])
        # (the openings of the automatic opening are as small as MIN_OPENING)
        opening_tolerance = min(tolerance, MIN_OPENING / 10) if automatic else tolerance
        expected, setpoint, reasons = _pmv_mixed_mode_opening(values, inputs, outputs.starts)
        rows, line = _mismatch_rows(outputs.timestamps, values['reported_setpoint'], setpoint, zone,
                                    'Check2_VentilationSetpoint',
                                    f'the ventilation setpoint of the {name} against the middle of its setpoints',
                                    tolerance)
        mismatches.extend(rows)
        lines.append(line)
        key = sensors[f'OpT_{zone}'.upper()][0] if f'OpT_{zone}'.upper() in sensors else None
        if load and key is not None:
            kinds[zone] = key, values['without_cooling']
        if rule or automatic:
            # What the index grows for each kelvin, its setpoints as operative temperatures, and the decision
            thermostat = [None if key is None else outputs.get(key, variable) for variable in mm.THERMOSTAT_OUTPUTS]
            values['thermostat'] = None if any(reported is None for reported in thermostat) else thermostat
            growth, temperatures = _pmv_setpoint_temperatures(values, setpoint, outputs.starts)
            if values['thermostat'] is None:
                lines.append(f"  '{zone}' Check2_IndexGrowth: not checked, without the outputs "
                             f"{' and '.join(repr(output) for output in mm.THERMOSTAT_OUTPUTS)} of its zone at timestep "
                             f"frequency.")
            compared = [(values['growth'], growth, 'Check2_IndexGrowth', f'what the {name} grows for each kelvin against '
                         f'the air temperatures that its thermostat followed in the previous timestep')]
            compared += [(values[level], temperatures[level], 'Check2_SetpointTemperatures', f'the {side} setpoint of '
                          f'the {name} as an operative temperature (°C)') for level, side in (
                             ('low_temperature', 'heating'), ('high_temperature', 'cooling'),
                             ('ventilation_temperature', 'ventilation'))]
            if rule:
                compared.append((values['decision'], reasons, *_WINDOW_DECISION[1:]))
            if automatic:
                compared.append((values['reported_opening'], values['automatic'], 'Check2_AutomaticOpening',
                                 'the opening factor that it needs'))
            for reported, own, check, what in compared:
                if np.isfinite(own).any():
                    # (they are calculated from the outputs: with little tolerance)
                    rows, line = _mismatch_rows(outputs.timestamps, reported, own, zone, check, what,
                                                opening_tolerance if check == 'Check2_AutomaticOpening'
                                                else min(tolerance, 0.001))
                    mismatches.extend(rows)
                    lines.append(line)
        found = values['found']
        difference = np.abs(found - expected)
        checked = np.isfinite(difference)
        description = f'its opening factor against that of the EMS program of its zone, {mm.PROGRAM_PREFIX}{zone}'
        if values['without_cooling']:
            description += ', that of a zone that nothing cools'
        if automatic:
            description += f', with ventilation_control {AUTOMATIC_OPENING}'
        if rule:
            description += f", with mixed_mode_control='{RULE}'"
        if not checked.any():
            lines.append(f"  '{zone}': not checked, what its program measures in each opening (which the warm-up days "
                         f"leave) is not known in any timestep of the outputs.")
            continue
        bad = np.flatnonzero(checked & (np.where(checked, difference, 0) > opening_tolerance))
        for position in bad:
            state = (f"{name} {values['index'][position]:.4f}, ventilation setpoint {setpoint[position]:.4f}, cooling "
                     f"setpoint {values['high'][position]:.4f}, operative temperature "
                     f"{values['operative'][position]:.2f} °C, outdoor air {values['outdoor'][position]:.2f} °C, wind "
                     f"speed {values['wind'][position]:.2f} m/s, occupied {bool(values['occupied'][position] > 0)}, "
                     f"HVAC system {'off' if values['hvac_off'][position] else 'on'} in the previous timestep")
            mismatches.append({
                'timestep': outputs.timestamps[position],
                'zone_or_window': zone,
                'check': 'Check2_OpeningFactor',
                'description': (f'The opening factor of the windows of {zone} is {found[position]:.6f} instead of '
                                f'{expected[position]:.6f}, that of its EMS program ({state})'),
                'value_found': round(float(found[position]), 6),
                'value_expected': round(float(expected[position]), 6),
            })
        lines.append(f"  '{zone}' Check2_OpeningFactor ({description}): {len(bad)} mismatch(es) in "
                     f"{int(checked.sum())} timesteps; open in {int((found > 0).sum())}")
        # Each window has the opening factor of its zone: that of its surface (AirflowNetwork), or the value of its
        # ventilation schedule
        program = programs.get(f'{mm.PROGRAM_PREFIX}{zone}'.upper())
        for window in mm._zone_windows(program) if program is not None else []:
            actuator = actuators.get(window.upper())
            if actuator is None:
                continue
            component = str(actuator.Actuated_Component_Unique_Name)
            scheduled = 'SCHEDULE' in str(actuator.Actuated_Component_Type).upper()
            variable = 'Schedule Value' if scheduled else 'AFN Surface Venting Window or Door Opening Factor'
            reported = outputs.get(component, variable)
            if reported is None:
                lines.append(f"  '{component}': not checked, without its output '{variable}' at timestep frequency "
                             f"(a window of {zone}).")
                continue
            rows, line = _mismatch_rows(outputs.timestamps, reported, found, component, 'Check2_OpeningFactor',
                                        f'its opening factor against that which the EMS gives to the windows of '
                                        f'{zone}', opening_tolerance)
            mismatches.extend(rows)
            lines.append(line)
        # No setpoints while the windows have an opening: the PMV setpoints of a zone without occupants
        opened = found > 0
        schedules = [None if key is None else outputs.get(f'{prefix}_{key}', 'Schedule Value')
                     for prefix in ('PMV_H_SP', 'PMV_C_SP')]
        if any(schedule is None for schedule in schedules):
            lines.append(f"  '{zone}' Check2_NoSetpoints: not checked, without the values of the schedules of the PMV "
                         f"setpoints of its thermostat at timestep frequency.")
        else:
            for schedule, none, side in zip(schedules, (-100.0, 100.0), ('heating', 'cooling')):
                rows, line = _mismatch_rows(outputs.timestamps, schedule, np.where(opened, none, np.nan), zone,
                                            'Check2_NoSetpoints',
                                            f'the PMV {side} setpoint of its thermostat while its windows have an '
                                            f'opening', tolerance)
                mismatches.extend(rows)
                lines.append(line)
        # ... and its air temperature setpoints, which are those that switch its HVAC system off (the PMV setpoints
        # alone leave the limits of the air temperature of the thermostat): -100 and 100 °C while its windows have an
        # opening, and its own in the other timesteps, in which the EMS gives them back to the thermostat
        for variable, none, side in zip(mm.THERMOSTAT_OUTPUTS, (-100.0, 100.0), ('heating', 'cooling')):
            reported = None if key is None else outputs.get(key, variable)
            if reported is None:
                lines.append(f"  '{zone}' Check2_NoSetpoints: not checked, without the output '{variable}' of its zone "
                             f"at timestep frequency (the {side} setpoint of the air temperature of its thermostat).")
                continue
            what = f'the {side} setpoint of the air temperature of its thermostat (°C)'
            rows, line = _mismatch_rows(outputs.timestamps, reported, np.where(opened, none, np.nan), zone,
                                        'Check2_NoSetpoints', f'{what} while its windows have an opening', tolerance)
            mismatches.extend(rows)
            lines.append(line)
            closed = ~opened & np.isfinite(reported)
            kept = np.flatnonzero(closed & (np.abs(reported - none) <= max(tolerance, 0.5)))
            mismatches.extend({
                'timestep': outputs.timestamps[position],
                'zone_or_window': zone,
                'check': 'Check2_NoSetpoints',
                'description': (f'{what} is {reported[position]:.1f} without an opening of its windows: the EMS has '
                                f'not given its setpoints back to the thermostat'),
                'value_found': round(float(reported[position]), 6),
                'value_expected': float('nan'),
            } for position in kept)
            lines.append(f"  '{zone}' Check2_NoSetpoints ({what}, which is its own without an opening of its windows): "
                         f"{len(kept)} mismatch(es) in {int(closed.sum())} timesteps")
        # Neither heating nor cooling while the windows have an opening: what the EMS read of the HVAC system at the
        # beginning of the next timestep (that of the first timestep of an environment is of its warm-up days)
        after = np.abs(values['load']) if load else values['cooling'] + values['heating']
        after = np.r_[after[1:], np.nan]
        after[np.r_[outputs.starts[1:], True]] = np.nan
        what = ('the load to the setpoints of its thermostat' if load else 'the rates of its coils')
        rows, line = _mismatch_rows(outputs.timestamps, np.where(opened, after, np.nan),
                                    np.where(opened, 0.0, np.nan), zone, 'Check2_CoilsOff',
                                    f'{what} (W) that the EMS read after each timestep in which its windows have an '
                                    f'opening', tolerance)
        mismatches.extend(rows)
        lines.append(line + (_LOAD_NOTE if load else ''))
        # ... and the means of the rates of its coils in those timesteps, if the outputs have them
        if not load:
            rates = [outputs.get(*sensors[f'{sensor}_{zone}'.upper()]) for sensor in ('CoolCoil', 'HeatCoil')
                     if f'{sensor}_{zone}'.upper() in sensors]
            if len(rates) == 2 and all(rate is not None for rate in rates):
                working = np.where(opened, rates[0] + rates[1], np.nan)
                rows, line = _mismatch_rows(outputs.timestamps, working, np.where(opened, 0.0, np.nan), zone,
                                            'Check2_CoilsOff',
                                            'the rates of its coils (W) while its windows have an opening', tolerance)
                mismatches.extend(rows)
                lines.append(line)
    if kinds:
        lines[1:1] = _equipment_notes(building, kinds, 'give the inputs of its mixed mode to the model again '
                                                       '(accim.sim.pmv_mixed_mode.set_mixed_mode_inputs)')
    return mismatches, lines


class AccimSimulationVerifier:
    """
    Checks 1 and 2 of :func:`verify_accim_simulation` as an object: the timesteps in which the HVAC system of a zone
    is on and does not hold its setpoint, and the operation of the windows in mixed mode.

    Since accim 1.2.0 this class runs the code of the function (before, it had its own checks 1 and 2, with other
    criteria and identifiers, and it raised a ``ValueError`` with the zones whose names have ':').
    :func:`verify_accim_simulation` also has checks 3 to 6, of the values that the EMS calculates.

    Parameters
    ----------
    eso_file_path : str
        The ESO file of the simulation. If the CSV file of ``ReadVarsESO`` is next to it (the same name, with
        ``.csv``), it is read instead, without running ``ReadVarsESO``.
    idf_path : str
        The IDF that was simulated.
    eplus_install_dir : Optional[str], default None
        The folder of EnergyPlus, for ``ReadVarsESO`` (when the ESO file is read).
    tolerance : float, default 0.1
        The difference between the operative temperature of a zone and its setpoint that check 1 allows (°C).
    calculation_tolerance : float, default 0.001
        The largest difference between the opening factor of a window and that of its EMS programs (check 2).

    Attributes
    ----------
    summary : str
        The lines of the summary of both checks.
    violations : Dict[str, pd.DataFrame]
        ``'setpoint'``: the timesteps of check 1 (``Check1_Cooling`` and ``Check1_Heating``): the system of a zone is
        on and the zone is beyond its setpoint by more than ``tolerance``. They are not mismatches of the EMS: they
        tell of the capacity or the response of the HVAC system. ``'window'``: the mismatches of check 2
        (``Check2_OpeningFactor``): the opening factor of a window is not that of its EMS programs; with
        ``mixed_mode_control='rule'``, those of the decision of the rule (``Check2_WindowDecision``); and, with it, with
        ``hvac_off_with_windows_open`` and in the mixed mode of the setpoints based on the PMV, those of the setpoints
        of the thermostat and of the HVAC system with the windows open (``Check2_NoSetpoints``,
        ``Check2_CoilsOff``; ``Check2_SetpointsBack``, but in that of the PMV, those of the thermostat with
        the windows closed; and ``Check2_VentilationSetpoint``, ``Check2_IndexGrowth`` and
        ``Check2_SetpointTemperatures`` of that mixed mode). Their columns are
        ``['timestep', 'zone_or_window', 'check', 'description', 'value_found', 'value_expected']``.
    summary_table_setpoint : pd.DataFrame
        The number of rows of ``violations['setpoint']`` of each zone and check, with the columns
        ``['zone_or_window', 'check', 'count']``.
    summary_table_window : pd.DataFrame
        The number of rows of ``violations['window']`` of each window and check.

    Notes
    -----
    Check 2 needs the outputs at timestep frequency (the EMS opens and closes each window with the operative
    temperature and the HVAC system of the previous timestep), and the outdoor air temperature and the wind speed of
    the zones to be exact (``output_type='detailed'`` adds them): see :func:`verify_accim_simulation`.
    """
    def __init__(
            self,
            eso_file_path: str,
            idf_path: str,
            eplus_install_dir: Optional[str] = None,
            tolerance: float = 0.1,
            calculation_tolerance: float = 1e-3,
    ):
        self.eso_file_path = eso_file_path
        self.idf_path = idf_path
        self.eplus_install_dir = eplus_install_dir
        self.tolerance = tolerance
        self.calculation_tolerance = calculation_tolerance

        self.summary: str = ""
        self.violations: Dict[str, pd.DataFrame] = {
            "setpoint": pd.DataFrame(columns=_MISMATCH_COLUMNS),
            "window": pd.DataFrame(columns=_MISMATCH_COLUMNS),
        }
        self.summary_table_setpoint: pd.DataFrame = pd.DataFrame(columns=['zone_or_window', 'check', 'count'])
        self.summary_table_window: pd.DataFrame = pd.DataFrame(columns=['zone_or_window', 'check', 'count'])

        self._evaluate()

    def _evaluate(self):
        from accim.sim.accis import load_idf

        # The CSV file of ReadVarsESO next to the ESO file, if any: the same outputs, without running ReadVarsESO
        csv_path = os.path.splitext(self.eso_file_path)[0] + '.csv'
        if os.path.exists(csv_path):
            print(f"Reading CSV file directly: {csv_path}")
            # The first date and time of the run period, from the ESO file, if it is there
            start = _eso_run_period_start(self.eso_file_path) if os.path.exists(self.eso_file_path) else None
            data = read_csv_outputs(csv_path, only_run_period=True, run_period_start=start)['data']
        else:
            print(f"Reading ESO file: {self.eso_file_path}")
            data = read_eso_using_readvarseso(
                eso_file_path=self.eso_file_path,
                eplus_install_dir=self.eplus_install_dir,
                only_run_period=True,
                cleanup=False,
            )['data']
        if all(frame.empty for frame in data.values()):
            warnings.warn("No simulation output data found in the ESO file.")
            self.summary = "Verification failed: No simulation output data found."
            return

        print(f"Reading IDF: {self.idf_path}")
        building = load_idf(self.idf_path)
        not_met, setpoint_lines = _setpoints_not_met(building, data, self.tolerance)
        mismatches, window_lines = _window_mismatches(building, data, self.calculation_tolerance)
        # ... and the windows of the mixed mode of the setpoints based on the PMV (accim.sim.pmv_mixed_mode)
        for check in (_hvac_off_mismatches, _pmv_window_mismatches):
            more_mismatches, more_lines = check(building, data, self.calculation_tolerance)
            mismatches, window_lines = mismatches + more_mismatches, window_lines + more_lines

        self.violations["setpoint"] = pd.DataFrame(not_met, columns=_MISMATCH_COLUMNS)
        self.violations["window"] = pd.DataFrame(mismatches, columns=_MISMATCH_COLUMNS)
        for name in ('setpoint', 'window'):
            rows = self.violations[name]
            if len(rows):
                table = rows.groupby(['zone_or_window', 'check']).size().rename('count').reset_index()
                setattr(self, f'summary_table_{name}', table)

        lines: List[str] = []
        if setpoint_lines:
            lines += ['[Check 1: The setpoints of the zones while their HVAC systems are on]', *setpoint_lines,
                      f'{len(not_met)} timestep(s) with the HVAC system of a zone on and the zone beyond its setpoint '
                      f'(they are not mismatches of the EMS).']
        if window_lines:
            unchecked = sum(bool(_NOT_CHECKED.search(line)) for line in window_lines)
            lines += ['[Check 2: The operation of the windows]', *window_lines,
                      f'{len(mismatches)} mismatch(es) of the operation of the windows'
                      + (f' in what was checked: {unchecked} line(s) above say what was not, and why.' if unchecked
                         else '.')]
        self.summary = '\n'.join(lines)
        print(self.summary)
