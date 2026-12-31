# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""Setpoints that the EMS cannot calculate, which Python sets in the backend of the Python API of EnergyPlus
(:mod:`accim.sim.energyplus_api`): the setpoints of the operative temperature of the adaptive thermal heat balance
(ATHB), proposal A4.

The ATHB framework (Schweiker & Wagner, 2015, Building and Environment 94, 252–262; Schweiker, 2022, Indoor Air 32,
e13018) adds the physiological, behavioural and psychological adaptation to the heat balance model of Fanger. accim
uses the implementation of pythermalcomfort (``pythermalcomfort.models.pmv_athb``, version 4.8.1, whose coefficients
are those of the models "Trm * METad" of the clothing and "Lad * Trm * METad" of the thermal sensation of Schweiker,
2022), with the running mean outdoor temperature trm (°C) and the metabolic rate met (met):

- physiological adaptation: met_adapted = met − 0.234·trm/58.2 (:func:`athb_met`);
- behavioural adaptation: clo_adapted = 10^(−0.17168 − 0.000485·trm + 0.08176·met_adapted
  − 0.00527·trm·met_adapted) (:func:`athb_clo`), unless the clothing insulation is given;
- the PMV of Fanger with met_adapted and clo_adapted (and no external work), the transfer coefficient
  ts = 0.303·exp(−0.036·met_adapted·58.15) + 0.028, and the thermal load L_adapted = PMV/ts;
- psychological adaptation: ATHB_PMV = 1.484 + 0.0276·L − 0.9602·met_adapted − 0.0342·trm + 0.0002264·L·trm
  + 0.018696·met_adapted·trm − 0.0002909·L·met_adapted·trm, rounded to 3 decimals.

The EMS cannot calculate it: it needs the whole PMV (with the iteration of the temperature of the clothing surface)
with the adapted clothing and metabolic rate in each timestep, and EnergyPlus only calculates the PMV with the
parameters of the People objects. :func:`apply_athb_setpoints` prepares a model with the ACCIS and returns an
:class:`AthbSetpointHook`, which the backend of the Python API runs at the beginning of each timestep before the EMS
programs (``run_ep(backend='api')``, which makes the hook of each model from the arguments that the model keeps, as
``run_simulation(..., kept_hook=True)``; or the hook itself, ``run_ep(backend='api', hooks=[hook])`` and
``run_simulation(..., before_programs=[hook])``): for each zone,
it finds by bisection the operative temperatures whose ATHB_PMV (with the air temperature and the mean radiant
temperature equal to them, and the relative humidity of the zone) is the heating and the cooling setpoints of the
ATHB, and gives them to the ACCIS instead of the adaptive setpoints (:mod:`accim.sim.ems.hook_setpoints`: the program
``ApplyHookSetpoints_<zone>``, which ``RunACCIS_<zone>`` runs right after SetAST, takes them as the limits of the
comfort band, so that the thermostats get them with the tolerance of the setpoints of the zone, and the minimum and
maximum of the setpoints, the hour counters and the outputs of the setpoints of the zone follow them); it also reports
the ATHB_PMV of each zone (``ATHB_PMV_<zone>``, from its mean air and mean radiant temperatures and relative humidity)
and the adapted clothing and metabolic rate (``ATHB_clo_<zone>`` and ``ATHB_met_<zone>``). As the other sensors of the
EMS at the beginning of the timestep, that of the air temperature of the zone reads its mean in the previous timestep
and that of its relative humidity its value in the last system timestep of the previous timestep (the output of that
timestep is the mean of its system timesteps, which differs where EnergyPlus shortens them); that of its mean radiant
temperature reads the one that EnergyPlus has calculated for the timestep itself (measured on 2026-11-12 and
2026-11-19 with the sensors of the hook of the SET, which read the same outputs), and trm is the
running mean outdoor temperature of CEN 15251 of EnergyPlus (the sensor ``RMOT`` of the ACCIS, α = 0.8, as EN 16798-1).
The
setpoints out of ``temperature_range`` are its limits: the hook reports the hours in which a setpoint of a zone is at
one of them (``ATHB_saturated_<zone>``, summed) and warns at the end of the simulation (task H4 of the review of accim
1.2.0, finding A4-1). The metabolic rate and the air speed of the hook are not those of the People objects, which
EnergyPlus uses for the internal gains and its own thermal comfort outputs, unless they are None, with which the hook
reads them from the People object of each zone in each timestep (finding A4-2 of v04): their activity level is in
W/person, and 1 met is 58.2 W/m² (ISO 7730:2025) times the body surface area of 1.8 m² of the Input Output Reference
of EnergyPlus (the field Activity Level Schedule Name of People; that of its Fanger and KSU models, while the code of
its Pierce model takes 1.8258 m²), about 104.8 W/person (:data:`MET_ACTIVITY_LEVEL`); and ``air_speed`` is the relative
air speed of pythermalcomfort, which for met > 1 is the air speed of the zone plus 0.3·(met − 1)
(:func:`relative_air_speed`, as ASHRAE 55 and ISO 7730). The hook warns with a metabolic rate out of
0.8 to 4 met or an air speed above 1 m/s, the ranges within which ISO 7730:2025 (section 4) uses the PMV
(:data:`accim.constants.PMV_MET_RANGE`, :data:`accim.constants.PMV_INPUT_RANGES`; finding A4-3).
pythermalcomfort is optional (``pip install accim[comfort]``, Python 3.11 or later); the EMS backend cannot run the hook
(``run_ep(backend='ems', hooks=...)`` raises ``NotImplementedError``), and without it the setpoints are those of the
ACCIS.

The setpoints of the standard effective temperature (SET), proposal A6, work in the same way
(:func:`apply_set_setpoints`, :class:`SetSetpointHook`): the operative temperatures whose SET of pythermalcomfort
(``pythermalcomfort.models.set_tmp``, :func:`standard_effective_temperature`) is the heating and the cooling setpoints
of the SET. With the metabolic rate, the clothing insulation and the air speed of the hook, they depend on the relative
humidity of the zone only, so the hook can calculate them for each relative humidity when it is made and interpolate
them (``method='table'``, the default, which calculates no setpoint in the callbacks of EnergyPlus), or calculate
them by bisection in each timestep (``method='bisection'``); with either method, the hook reports the SET of each
zone (``SET_<zone>``: one SET for each zone and timestep; since 2026-12-23, and with ``method='bisection'`` only
before), the setpoints of the SET themselves (``SET Heating Setpoint_<zone>`` and ``SET Cooling Setpoint_<zone>``,
°C of SET, since 2026-12-23: the outputs of the index and of its setpoints, as those of the setpoints based on the
PMV of :mod:`accim.sim.pmv_index`, ``PMV_<zone>`` and ``PMV Heating Setpoint_<zone>``), the inputs of the SET of each
zone as it used them (``SET Input Air Temperature_<zone>``, ``SET Input Mean Radiant Temperature_<zone>``, ``SET Input
Air Speed_<zone>``, ``SET Input Relative Humidity_<zone>``, ``SET Input Metabolic Rate_<zone>``, ``SET Input Clothing
Insulation_<zone>`` and ``SET Input Posture_<zone>``; since 2026-12-23, :func:`set_input_outputs`: with them, the
results of a simulation have all the data of the SET of each zone, and :func:`standard_effective_temperature` of the
inputs of a timestep is its ``SET_<zone>``) and the hours in
which a setpoint of a zone is at a limit of the range of the bisection
(``SETsaturated_<zone>``), and warns of them after the simulation, as that of the ATHB. ``set_tmp`` is compiled by
numba: in the development environment of accim 1.2.0 (Python 3.14.3, numba 0.68.1, pythermalcomfort 4.8.1, EnergyPlus
25.1), its first call in a process stopped it with an access violation when the library of the API of EnergyPlus had
been loaded in the process before (in a callback of the API, or before the simulation), and worked when it was made
before loading that library, after which it also works in the callbacks; the review of 1.2.0 ran it inside the
callbacks with Python 3.12 and numba 0.68.1 without such a call. So ``run_simulation`` calls the method ``prepare`` of
the hooks in the process of the simulation before it loads the library (:meth:`SetSetpointHook.prepare`). Since
2026-12-10, accim calculates the SET with the function of the two-node model that ``set_tmp`` calls for each set of
inputs, which numba compiles too, once the first SET of the process has compared both: the same SET, bit by bit, in
about a seventh of the time of each call (:func:`standard_effective_temperature`). Those of the
predicted percentage of dissatisfied (PPD) of the categories of ISO 7730:2025 (Table A.1: PPD < 6, 10, 15 and 25 %) are
those of the PMV of :func:`accim.sim.apmv.apply_pmv_setpoints` (−0.2 and 0.2, −0.5 and 0.5, −0.7 and 0.7, and −1.0 and
1.0), which the EMS controls. With ``method='bisection'``, the metabolic rate, the clothing insulation and the air speed
can also be those of the schedules of the People object of each zone in each timestep (``None``), and the mean radiant
temperature that of the zone (``tr_mode='zone'``: the unknown of the bisection is then the air temperature, which the
hook converts to the operative temperature of the thermostats of the ACCIS, (air + mean radiant temperature)/2; the
range of the bisection, ``temperature_range``, is that of those setpoints, with both values of ``tr_mode``). With
``air_speed_heating``, the air speed is that of the fans that the occupants control, which they have only when they
need it: the heating setpoint is inverted with ``air_speed_heating``, and the SET of the zones is that without the
fans while it is not above the cooling setpoint of the SET.

The causal SET model of Sun, Brager and Schiavon (2026), Energy and Buildings 370, 118097 (Fig. 7a: TSV = 0.11·SET −
2.6, so the comfort band of TSV ±0.5 is 19.1 to 28.2 °C of SET and the neutral SET 23.6 °C), is comfort standard 24,
'INT Sun2026 SET' (block F of the proposals of accim 1.2.0, task F1): :func:`apply_sun2026_setpoints` prepares a model
with the ACCIS and returns a :class:`Sun2026SetpointHook`, a hook of the SET by bisection whose SET setpoints are those
of the model (:func:`sun2026_set_setpoints`), with the inputs of the People objects and, by default, the mean radiant
temperature of each zone, and which reports the causal TSV of each zone and its occupied hours within the band.

The PMV of Fanger as setpoints of the operative temperature (decision of the author of 2026-11-24,
``notes/decisions.md``) works as the SET by bisection: :func:`apply_pmv_hook_setpoints` prepares a model with the ACCIS
and returns a :class:`PmvSetpointHook`, which inverts the PMV of pythermalcomfort (:func:`fanger_pmv`) to the
temperatures whose PMV is its heating and cooling setpoints (-0.5 and 0.5 by default), with the inputs of the People
objects and the mean radiant temperature of each zone. :func:`accim.sim.apmv.apply_pmv_setpoints` controls the PMV
with the Fanger thermostats of EnergyPlus instead, in models without the ACCIS.

The models can have full air-conditioning or be in mixed mode (script types 'vrf_mm' and 'ex_mm'; decision of the
author of 2026-11-24, before which the hooks needed full air-conditioning): in mixed mode, the windows follow the
setpoints of the hook as the thermostats do, and with the ventilation controls 0 and 2 their ventilation setpoint is
the midpoint of the setpoints of the hook (:mod:`accim.sim.ems.hook_setpoints`).

The models keep the arguments of their hooks (since accim 1.2.0; the task "A4 and A6" of 2026-12-10): the functions
that prepare them (:func:`apply_set_setpoints`, :func:`apply_sun2026_setpoints`, :func:`apply_athb_setpoints` and
:func:`apply_pmv_hook_setpoints`) write them as the lines of an EMS program that nothing runs
(:mod:`accim.sim.ems.hook_arguments`), with the kind of the hook (1, the SET; 2, comfort standard 24; 3, the ATHB; 4,
the PMV), so that the hook of a model can be made again from the model or from its file, in another process or another
day (:func:`hook_from_model`, :func:`hook_from_file`, :meth:`SetSetpointHook.from_model`,
:meth:`AthbSetpointHook.from_model`), and its arguments changed in the model (:func:`modify_set_setpoints`, which also
takes the setpoints of the SET by their midpoint and the width of their band, with which they cannot cross each other;
:func:`modify_athb_setpoints` and :func:`modify_pmv_hook_setpoints`). The parametric module
(:mod:`accim.parametric_and_optimisation`, the parameters types 'set setpoints', 'sun2026 setpoints', 'athb setpoints'
and 'pmv hook setpoints') changes them in each model of a study and makes the hook of each simulation in its own
process (:mod:`accim.sim.energyplus_api.model_hooks`).

The inputs of the occupants of which a model keeps no number are those that its hook reads from the People objects
(:func:`kept_people_inputs`), with EMS sensors of the schedules that the People objects had when the model was
prepared. When the People objects get other schedules afterwards (:func:`accim.sim.apmv.set_pmv_input_parameters`),
:func:`update_people_sensors` makes those sensors read them: the parameters of the schedules of the People objects of
the parametric module (``clothing_insulation``, ``activity_level_cooling_season``...) do so in each model of a study.
"""

import functools
import importlib
import inspect
import math
import numbers
import os
import warnings
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from accim.constants import PMV_BODY_SURFACE_AREA, PMV_INPUT_RANGES, PMV_MET_RANGE
from accim.sim.ems.design_day_mean import SIZING_DONE, VARIABLE as DESIGN_DAY_MEAN
from accim.sim.ems.hook_setpoints import HUMIDITY_PREFIX
from accim.sim.ems.own_names import check_own_ems_names

__all__ = [
    'ATHB_SATURATED',
    'ATHB_TEMPERATURE_RANGE',
    'AthbSetpointHook',
    'MET_ACTIVITY_LEVEL',
    'MissingOccupantInputs',
    'PMV_HOOK_SATURATED',
    'PMV_HOOK_TEMPERATURE_RANGE',
    'PmvSetpointHook',
    'SET_HEATING_WARNING_TEMPERATURE',
    'SET_METHODS',
    'SET_INPUT_OUTPUTS',
    'SET_SATURATED',
    'SET_SETPOINT_OUTPUTS',
    'SET_TEMPERATURE_RANGE',
    'SUN2026_COMFORT_MODES',
    'SUN2026_EXTRAPOLATED_TSV_LIMITS',
    'SUN2026_NEUTRAL_SET',
    'SUN2026_TSV_INTERCEPT',
    'SUN2026_TSV_LIMIT',
    'SUN2026_TSV_SLOPE',
    'SetSetpointHook',
    'Sun2026SetpointHook',
    'TR_MODES',
    'add_people_input_outputs',
    'apply_athb_setpoints',
    'apply_pmv_hook_setpoints',
    'apply_set_setpoints',
    'apply_sun2026_setpoints',
    'athb_clo',
    'athb_met',
    'athb_pmv',
    'causal_tsv',
    'check_sun2026_arguments',
    'check_sun2026_model',
    'fanger_pmv',
    'hook_from_file',
    'hook_from_model',
    'kept_people_inputs',
    'modify_athb_setpoints',
    'modify_pmv_hook_setpoints',
    'modify_set_setpoints',
    'people_inputs',
    'pmv_hook_zone_outputs',
    'relative_air_speed',
    'set_input_outputs',
    'set_of_results',
    'set_zone_outputs',
    'standard_effective_temperature',
    'sun2026_set_setpoints',
    'sun2026_zone_outputs',
    'update_people_sensors',
    'zone_outputs',
]

#: The range of the operative temperature (°C) within which the hook looks for the setpoints of the ATHB: the air
#: temperature of 10 to 30 °C within which ISO 7730:2025 (section 4) uses the PMV (the air temperature and the mean
#: radiant temperature are both the operative temperature); the setpoints out of it are its limits.
ATHB_TEMPERATURE_RANGE = (10.0, 30.0)
#: The calling point at which the hook sets the setpoints, that of the programs of the ACCIS
_CALLING_POINT = 'BEGINTIMESTEPBEFOREPREDICTOR'
#: The kind of simulation of the run periods of the weather file in the API of EnergyPlus (``kind_of_sim``, the
#: KindOfSim RunPeriodWeather of EnergyPlus; the sizing periods have other values)
_RUN_PERIOD_WEATHER = 3
#: The EMS sensors that apply_athb_setpoints adds to each zone: prefix -> output variable of EnergyPlus
_SENSORS = {
    'ATHB_MAT': 'Zone Mean Air Temperature',
    'ATHB_MRT': 'Zone Mean Radiant Temperature',
    'ATHB_RH': 'Zone Air Relative Humidity',
}
#: The EMS output variables of each zone: prefix (of the global variable and the output) -> units
_OUTPUTS = {'ATHB_PMV': '', 'ATHB_clo': 'clo', 'ATHB_met': 'met'}
#: The summed EMS output variable of each zone of the hours in which a setpoint of the ATHB is at a limit of
#: ``temperature_range`` (task H4 of the review of accim 1.2.0, finding A4-1)
ATHB_SATURATED = 'ATHB_saturated'
_SUMMED_OUTPUTS = {ATHB_SATURATED: 'H'}
#: The range of the operative temperature (°C) within which the hook of the SET looks for its setpoints: the air and
#: mean radiant temperatures of 10 to 40 °C, the limits of the inputs of the SET of pythermalcomfort
#: (``pythermalcomfort.models.set_tmp``, 4.8.1); the setpoints out of it are its limits. With ``tr_mode='zone'``, it is
#: the range of the setpoints of the thermostats too, (air + mean radiant temperature)/2 (the decision of the author of
#: 2026-11-18 in ``notes/decisions.md``), and the air temperatures of the bisection can be out of 10 to 40 °C: the SET
#: is calculated without the limits of the inputs of pythermalcomfort.
SET_TEMPERATURE_RANGE = (10.0, 40.0)
#: The methods of the setpoints of the SET (:class:`SetSetpointHook`): 'table' (the setpoints of each relative humidity,
#: calculated when the hook is made and interpolated) and 'bisection' (calculated in each timestep). With either one,
#: the hook reports the SET of each zone (since 2026-12-23; with 'bisection' only, before)
SET_METHODS = ('table', 'bisection')
#: The EMS sensors that apply_set_setpoints adds to each zone: its relative humidity (the setpoints of the SET depend on
#: it) and its mean air and mean radiant temperatures (the SET of the zone)
_SET_SENSORS = {
    'SET_MAT': 'Zone Mean Air Temperature',
    'SET_MRT': 'Zone Mean Radiant Temperature',
    'SET_RH': 'Zone Air Relative Humidity',
}
#: The EMS output variable of each zone with its SET, averaged (with either method since 2026-12-23): prefix -> units
_SET_OUTPUTS: Dict[str, str] = {'SET': 'C'}
#: The EMS output variables of each zone with the setpoints of the SET of its hook (°C of SET), averaged (since
#: 2026-12-23): those whose temperatures the hook gives to the ACCIS, the two numbers of ``apply_set_setpoints`` or
#: those of the comfort mode of comfort standard 24. They are named as the outputs of the setpoints based on the PMV
#: (``PMV Heating Setpoint_<zone>`` beside ``PMV_<zone>``, :func:`accim.sim.pmv_index.zone_outputs`): output (without
#: ``_<zone>``) -> the prefix of its EMS global variable, which cannot have spaces (heating, then cooling)
SET_SETPOINT_OUTPUTS: Dict[str, str] = {'SET Heating Setpoint': 'SET_H_SP', 'SET Cooling Setpoint': 'SET_C_SP'}
#: The EMS output variables of each zone with the inputs of its SET as the hook used them, averaged (since
#: 2026-12-23; the entry of ``TODO.md`` of that day on the data of the causal comfort zone in the ESO file), in the
#: order of the arguments of :func:`standard_effective_temperature`: the mean air temperature and the mean radiant
#: temperature that its sensors read (``SET_MAT_<zone>``, that of the previous timestep, and ``SET_MRT_<zone>``, that
#: of the timestep itself), the air speed, the relative humidity that its sensor read, the metabolic rate and the
#: clothing insulation of the occupants (those of the hook or of the People object of the zone; with
#: ``air_speed_heating``, the air speed of the two with which the SET of the zone was calculated), and their posture
#: (1, 'sitting'; 2, 'standing': the numbers with which a model keeps ``position``). The hook sets the seven with
#: ``SET_<zone>``, in the timesteps in which it calculates it, so they are the inputs of the SET that the model
#: reports in every timestep: in those in which the hook calculates no SET of the zone (an activity level of 0, for
#: instance), all of them keep their values, as ``SET_<zone>`` does, and they are 0 until the first one of each
#: environment. (``HookRH_<zone>``, the relative humidity that the hook reads in every timestep, which the models of
#: every hook report, is the same number in the timesteps with a SET, and not in the others.) Output (without
#: ``_<zone>``) -> (the prefix of its EMS global variable, units)
SET_INPUT_OUTPUTS: Dict[str, Tuple[str, str]] = {
    'SET Input Air Temperature': ('SETin_MAT', 'C'),
    'SET Input Mean Radiant Temperature': ('SETin_MRT', 'C'),
    'SET Input Air Speed': ('SETin_Vel', 'm/s'),
    'SET Input Relative Humidity': ('SETin_RH', '%'),
    'SET Input Metabolic Rate': ('SETin_Met', 'met'),
    'SET Input Clothing Insulation': ('SETin_Clo', 'clo'),
    'SET Input Posture': ('SETin_Posture', ''),
}
#: The summed EMS output variable of each zone of the hooks of the SET with the hours in which a setpoint is at a limit
#: of ``temperature_range`` (the SET of the setpoint is out of the range: finding A4-1 of v04, task A6 of the review of
#: accim 1.2.0), as ``ATHB_saturated`` of the hook of the ATHB; without '_' after SET, since Table averages the columns
#: whose names contain that of ``SET_<zone>``, ``EMS:SET_``
SET_SATURATED = 'SETsaturated'
_SET_SUMMED_OUTPUTS = {SET_SATURATED: 'H'}
#: The output variables of EnergyPlus of each zone that apply_set_setpoints requests, from which set_of_results
#: calculates the SET of the zones after the simulation
_SET_ZONE_VARIABLES = tuple(_SET_SENSORS.values())
#: The relative humidities (%) of the table of the setpoints of the SET of each hook
_SET_HUMIDITIES = tuple(float(value) for value in range(0, 101))
#: The radiant temperatures of the inversion of the SET (:class:`SetSetpointHook`): 'equal_air', the mean radiant
#: temperature equal to the air temperature (the setpoints are the operative temperatures whose SET is the setpoint of
#: the SET, as in proposal A6), and 'zone', the mean radiant temperature of the zone (the setpoints are the air
#: temperatures whose SET is it with that mean radiant temperature, converted to the operative temperatures of the
#: thermostats of the ACCIS, (air + mean radiant temperature)/2: decision of the author of 2026-11-10 in
#: ``notes/decisions.md``)
TR_MODES = ('equal_air', 'zone')
#: The numbers with which a model keeps the arguments of its hook of the SET that are not numbers
#: (:mod:`accim.sim.ems.hook_arguments`, :meth:`SetSetpointHook.kept_arguments`): argument -> value -> number
_KEPT_CODES: Dict[str, Dict[str, int]] = {
    'method': {'table': 1, 'bisection': 2},
    'tr_mode': {'equal_air': 1, 'zone': 2},
    'position': {'sitting': 1, 'standing': 2},
}
#: The activity level (W/person) of a metabolic rate of 1 met: 58.2 W/m² (Engineering Reference 25.2, equation 19.28,
#: hc = 5.66·(M/58.2 − 0.85)^0.39) times the body surface area with which EnergyPlus gives the activity levels per
#: person, 1.8 m² (Input Output Reference 25.2, 1.14.2.1.10; :data:`accim.constants.PMV_BODY_SURFACE_AREA`). The code
#: of the Pierce model of EnergyPlus divides the activity level by 1.8258 m² instead, so it reads 1.4 % less met from
#: the same schedule, which changes the SET by 0.01 to 0.03 K on average; the hooks keep 1.8 m² (task E-F1 measured
#: again, and decision 1 of 2026-11-12, ``notes/decisions.md``)
MET_ACTIVITY_LEVEL = 58.2 * PMV_BODY_SURFACE_AREA
#: The EMS sensors of the inputs of the People object of each zone (output variable Schedule Value of its schedules,
#: and Zone Thermal Comfort Clothing Value of the dynamic clothing model): input -> prefix
_PEOPLE_SENSORS = {
    'activity': 'SET_Act',
    'clothing': 'SET_Clo',
    'clothing_value': 'SET_CloValue',
    'clothing_method': 'SET_CloMethod',
    'air_speed': 'SET_Vel',
}
#: The EMS sensors of the inputs of the People object of each zone that the hook of the ATHB reads with ``met`` or
#: ``air_speed`` None (Schedule Value of its activity level and air velocity schedules; finding A4-2 of v04): input ->
#: prefix
_ATHB_PEOPLE_SENSORS = {'activity': 'ATHB_Act', 'air_speed': 'ATHB_Vel'}
#: The clothing insulation of the zones: from the clothing insulation schedule ('schedule'), from the output of the
#: dynamic clothing model of ASHRAE 55 of EnergyPlus ('dynamic'), or from one of them as the calculation method
#: schedule of the People object says (1 or 2, 'method'); by the Clothing Insulation Calculation Method of the People
#: object (Input Output Reference 25.2, 1.14.2.1.16 and 1.14.2.1.17)
_CLOTHING_SOURCES = {'CLOTHINGINSULATIONSCHEDULE': 'schedule', 'DYNAMICCLOTHINGMODELASHRAE55': 'dynamic',
                     'CALCULATIONMETHODSCHEDULE': 'method'}
#: The output of EnergyPlus with the clothing insulation of the dynamic clothing model of each People object, which
#: EnergyPlus 25.1 reported with the Pierce model and the method DynamicClothingModelASHRAE55 (and 0 with the method
#: ClothingInsulationSchedule; measured on 2026-11-10, task F1)
_CLOTHING_VALUE_OUTPUT = 'Zone Thermal Comfort Clothing Value'

# The causal SET model of Sun, Brager & Schiavon (2026), comfort standard 24 (block F, task F1) ----------------------

#: The causal relationship between the thermal sensation vote and the SET of Sun, Brager & Schiavon (2026), Energy and
#: Buildings 370, 118097, Fig. 7a: TSV = 0.11·SET − 2.6 (the ratios of their models SET = 0.26·Tout + 19.1 and TSV =
#: 0.03·Tout − 0.49 of the monthly mean outdoor air temperature, Tout)
SUN2026_TSV_SLOPE = 0.11
SUN2026_TSV_INTERCEPT = -2.6
#: The neutral SET (°C, TSV = 0) as Sun, Brager & Schiavon (2026) give it (2.6/0.11 = 23.64 °C)
SUN2026_NEUTRAL_SET = 23.6
#: The half-width of the comfort band of TSV that Sun, Brager & Schiavon (2026) publish (±0.5: 19.1 to 28.2 °C of SET,
#: which they round to 19 and 28 °C), the default of ``tsv_limit``; categories 80 and 90 give it
SUN2026_TSV_LIMIT = 0.5
#: The other half-widths that ``tsv_limit`` takes, a linear extrapolation of the published model (with a warning):
#: decision 2 of the author of 2026-11-10 (``notes/PROPUESTA_ADAPTACION_INTERIOR_v03.md``, section 6)
SUN2026_EXTRAPOLATED_TSV_LIMITS = (0.7, 1.0)
#: The comfort modes of comfort standard 24: 1, the setpoints whose SET is the limits of the band of TSV ±tsv_limit;
#: 2, those whose SET is the neutral SET ± an offset (K of SET)
SUN2026_COMFORT_MODES = {1: 'SET band', 2: 'SET neutral +/- offset'}
#: The heating setpoint (°C) below which the hook of comfort standard 24 warns in the zones without a minimum heating
#: setpoint (``heating_setpoint_minimum``): decision 3 of the author of 2026-11-10 (section 6 of the proposal of block
#: F; the inverted heating setpoint falls below it from 0.73 clo at 0.1 m/s)
SET_HEATING_WARNING_TEMPERATURE = 18.0
#: The EMS output variables of each zone of comfort standard 24, averaged (with the SET of the zone): prefix -> units
_SUN2026_OUTPUTS: Dict[str, str] = {'TSV_causal': ''}
#: The EMS output variable of each zone of comfort standard 24 with its occupied hours with the SET within the band
#: of TSV ±tsv_limit, summed
_SUN2026_HOURS = 'HoursInCausalBand'
#: The range of the operative temperature (°C) within which the hook of the PMV looks for its setpoints: that of the
#: hook of the ATHB (the air temperature of 10 to 30 °C within which ISO 7730:2025 uses the PMV)
PMV_HOOK_TEMPERATURE_RANGE = ATHB_TEMPERATURE_RANGE
#: The EMS output variable of each zone of the hook of the PMV (:class:`PmvSetpointHook`), averaged: its PMV
_PMV_HOOK_OUTPUTS: Dict[str, str] = {'HookPMV': ''}
#: The summed EMS output variable of each zone of the hook of the PMV with the hours in which a setpoint is at a limit
#: of ``temperature_range``
PMV_HOOK_SATURATED = 'HookPMVsaturated'
_PMV_HOOK_SUMMED_OUTPUTS = {PMV_HOOK_SATURATED: 'H'}


def athb_met(met: float, t_running_mean: float) -> float:
    """The metabolic rate with the physiological adaptation of the ATHB (met): met − 0.234·trm/58.2
    (``pythermalcomfort.models.pmv_athb``, 4.8.1; Schweiker, 2022, Table 1, MET = 48.5 − 0.23·Trm W/m²).

    :param met: The metabolic rate (met).
    :param t_running_mean: The running mean outdoor temperature (°C).
    """
    return float(met) - 0.234 * float(t_running_mean) / 58.2


def athb_clo(met: float, t_running_mean: float) -> float:
    """The clothing insulation with the behavioural adaptation of the ATHB (clo):
    10^(−0.17168 − 0.000485·trm + 0.08176·met_adapted − 0.00527·trm·met_adapted), with the adapted metabolic rate of
    :func:`athb_met` (``pythermalcomfort.models.pmv_athb``, 4.8.1; the model "Trm * METad" of Schweiker, 2022, Table 2).

    :param met: The metabolic rate (met), without the adaptation.
    :param t_running_mean: The running mean outdoor temperature (°C).
    """
    met_adapted = athb_met(met, t_running_mean)
    trm = float(t_running_mean)
    return 10 ** (-0.17168 - 0.000485 * trm + 0.08176 * met_adapted - 0.00527 * trm * met_adapted)


def _pmv_athb():
    try:
        from pythermalcomfort.models import pmv_athb
    except ImportError as error:
        raise ImportError('The setpoints of the ATHB need pythermalcomfort (4.8 or later, Python 3.11 or later): '
                          'install it with pip install accim[comfort] (or pip install pythermalcomfort).') from error
    return pmv_athb


def athb_pmv(air_temperature, mean_radiant_temperature, air_speed, relative_humidity, met, t_running_mean,
             clo: Any = 'adaptive'):
    """The ATHB_PMV of pythermalcomfort (``pythermalcomfort.models.pmv_athb``, see the module).

    :param air_temperature: The air temperature (°C), a number or an array.
    :param mean_radiant_temperature: The mean radiant temperature (°C).
    :param air_speed: The relative air speed (m/s).
    :param relative_humidity: The relative humidity (%).
    :param met: The metabolic rate (met), without the adaptation.
    :param t_running_mean: The running mean outdoor temperature (°C).
    :param clo: 'adaptive' for the clothing insulation of the behavioural adaptation, or the clothing insulation
        (clo), without it.
    :return: The ATHB_PMV (a number, or an array for arrays).
    :raises ImportError: If pythermalcomfort is not installed.
    """
    pmv_athb = _pmv_athb()
    result = pmv_athb(tdb=air_temperature, tr=mean_radiant_temperature, vr=air_speed, rh=relative_humidity, met=met,
                      t_running_mean=t_running_mean, clo=False if clo == 'adaptive' else clo).athb_pmv
    try:
        return float(result)
    except TypeError:
        return result


def relative_air_speed(air_speed, met):
    """The relative air speed of the occupants (m/s) of pythermalcomfort (``v_relative`` of
    ``pythermalcomfort.environment``, 4.8.1, before in ``pythermalcomfort.utilities``; as ASHRAE 55 and ISO 7730):
    above 1 met, the air speed plus 0.3·(met − 1), rounded to 3 decimals; the air speed otherwise. The hook of the ATHB
    gives it to the ATHB_PMV with the air velocity schedule of the People objects (``air_speed=None``).

    :param air_speed: The air speed of the zone (m/s), a number or an array.
    :param met: The metabolic rate (met).
    :return: The relative air speed (a number, or an array for arrays).
    :raises ImportError: If pythermalcomfort is not installed.
    """
    try:
        from pythermalcomfort.environment import v_relative
    except ImportError:
        try:
            from pythermalcomfort.utilities import v_relative
        except ImportError as error:
            raise ImportError('The setpoints of the ATHB need pythermalcomfort (4.8 or later, Python 3.11 or '
                              'later): install it with pip install accim[comfort] (or pip install '
                              'pythermalcomfort).') from error
    result = v_relative(air_speed, met)
    try:
        return float(result)
    except TypeError:
        return result


def _check_number(name: str, value: Any, low: Optional[float] = None, high: Optional[float] = None) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real) or not math.isfinite(value):
        raise ValueError(f'{name} must be a number, not {value!r}.')
    if (low is not None and value < low) or (high is not None and value > high):
        raise ValueError(f'{name} must be between {low} and {high}, not {value!r}.')
    return float(value)


def _warn_pmv_ranges(met: Optional[float], air_speed: Optional[float], where: str = '') -> bool:
    """Warn if the metabolic rate (met) or the air speed (m/s) of a hook are out of the ranges within which ISO
    7730:2025 (section 4) uses the PMV: 0.8 to 4 met (:data:`accim.constants.PMV_MET_RANGE`) and 0 to 1 m/s of
    relative air speed (:data:`accim.constants.PMV_INPUT_RANGES`). None is not checked; ``where`` (such as ' in the
    zone Block1_Zone1') goes into the messages. Return True if it warned."""
    warned = False
    low, high = PMV_MET_RANGE
    if met is not None and not low <= met <= high:
        warnings.warn(f'met is {met} met{where}, out of the range of {low} to {high} met within which ISO 7730:2025 '
                      f'(section 4) uses the PMV.', UserWarning, stacklevel=3)
        warned = True
    highest = PMV_INPUT_RANGES['air_velocity'][1]
    if air_speed is not None and air_speed > highest:
        warnings.warn(f'air_speed is {air_speed} m/s{where}, above the relative air speed of {highest} m/s up to which '
                      f'ISO 7730:2025 (section 4) uses the PMV.', UserWarning, stacklevel=3)
        warned = True
    return warned


def _in_run_period(controller) -> bool:
    """Whether the hours of a timestep count in the hours that a hook adds up: those of the run periods of the weather
    file out of their warm-up days, which the API of EnergyPlus tells (``kind_of_sim`` and ``warmup_flag``; the
    controller updates the built-in variable WarmupFlag only for the EMS programs that read it, finding A7 of the
    self-audit of 2026-11-11); with a controller without the API, those out of the warm-up days (its WarmupFlag)."""
    api, state = getattr(controller, 'api', None), getattr(controller, 'state', None)
    if api is None or state is None:
        return not controller.get('WarmupFlag')
    exchange = api.exchange
    return exchange.kind_of_sim(state) == _RUN_PERIOD_WEATHER and not exchange.warmup_flag(state)


def _check_before_programs(hook, controller) -> None:
    """Stop if a hook of the setpoints runs after the EMS programs: the program ApplyHookSetpoints_<zone> reads its
    setpoints in the programs of the timestep (:mod:`accim.sim.ems.hook_setpoints`)."""
    if any(item is hook for item in getattr(controller, 'after_programs', ())):
        raise RuntimeError(f'{type(hook).__name__} must run before the EMS programs: pass it as before_programs of '
                           f"run_simulation (run_ep(backend='api', hooks=[hook]) does it), since the program "
                           f'ApplyHookSetpoints_<zone> gives its setpoints to the ACCIS.')


def _give_setpoints(controller, zone: str, heating: float, cooling: float) -> None:
    """Give the setpoints of a hook to the ACCIS of a zone (the global variables of
    :mod:`accim.sim.ems.hook_setpoints`, which the program ApplyHookSetpoints_<zone> reads)."""
    from accim.sim.ems.hook_setpoints import zone_variables

    flag, heating_variable, cooling_variable = zone_variables(zone)
    controller.set(heating_variable, heating)
    controller.set(cooling_variable, cooling)
    controller.set(flag, 1.0)


def _give_no_setpoints(controller, zone: str) -> None:
    """Tell the EMS that a hook has run and gives no setpoints to a zone in the timestep (its flag at -1): the ACCIS
    keeps those of the comfort standard, and the program WarnMissingHook does not write that the hook is missing."""
    from accim.sim.ems.hook_setpoints import zone_variables

    controller.set(zone_variables(zone)[0], -1.0)


def _bisect(index, targets: Tuple[float, float], temperature_range: Tuple[float, float], tolerance: float,
            max_iterations: int) -> Tuple[float, float]:
    """The operative temperatures at which an index that grows with them is each of two targets, by one bisection of
    both: ``index(temperatures)`` gives the index of an array of two temperatures. The targets out of the range give
    its limits.

    The index gets arrays of numpy, as before, and the bisection does its own arithmetic with the numbers of Python
    (since 2026-12-10; before, with arrays of numpy of two values, which gave the same temperatures and took 0.1 ms of
    each bisection, a quarter of the time of that of the SET since its function takes less:
    :func:`standard_effective_temperature`).

    :return: The two temperatures, in the order of the targets.
    """
    import numpy as np

    targets = [float(target) for target in targets]
    lowest, highest = (float(limit) for limit in temperature_range)
    low, high = [lowest, lowest], [highest, highest]
    at_lowest, at_highest = index(np.array(low)), index(np.array(high))
    below_range = [at_lowest[n] >= targets[n] for n in (0, 1)]
    above_range = [at_highest[n] <= targets[n] for n in (0, 1)]
    for _ in range(max_iterations):
        if max(high[0] - low[0], high[1] - low[1]) <= tolerance:
            break
        middle = [(low[0] + high[0]) / 2, (low[1] + high[1]) / 2]
        values = index(np.array(middle))
        for n in (0, 1):
            if values[n] < targets[n]:
                low[n] = middle[n]
            else:
                high[n] = middle[n]
    heating, cooling = (lowest if below_range[n] else highest if above_range[n] else (low[n] + high[n]) / 2
                        for n in (0, 1))
    return heating, cooling


class AthbSetpointHook:
    """The hook of the backend of the Python API of EnergyPlus that sets the setpoints of the operative temperature of
    the ATHB in the zones of a model with the ACCIS (see the module); :func:`apply_athb_setpoints` prepares the model
    and returns it.

    It runs at the beginning of each timestep before the EMS programs (``before_programs`` of
    :func:`accim.sim.energyplus_api.run_simulation`; :func:`accim.run.run_ep` passes it so, since
    :attr:`runs_before_programs` is True): for each zone, it reads the running mean outdoor temperature (``RMOT``;
    while EnergyPlus sizes the systems, that of :mod:`accim.sim.ems.design_day_mean`) and the mean air temperature, mean
    radiant temperature and relative humidity of the zone (the sensors ``ATHB_MAT_<zone>``, ``ATHB_MRT_<zone>`` and
    ``ATHB_RH_<zone>``), finds by bisection the operative temperatures
    whose ATHB_PMV is ``athb_heating_setpoint`` and ``athb_cooling_setpoint`` (the ATHB_PMV grows with the operative
    temperature), within ``temperature_range`` and to ``tolerance_k``, gives them to the ACCIS as the limits of the
    comfort band (the variables of :mod:`accim.sim.ems.hook_setpoints`: the program ``ApplyHookSetpoints_<zone>``, run
    right after SetAST, gives the thermostats these setpoints with the tolerance of the setpoints of the zone, and the
    minimum and maximum of the setpoints, the hour counters and the outputs of the setpoints of the zone follow
    them) and sets the global variables ``ATHB_PMV_<zone>``, ``ATHB_clo_<zone>`` and ``ATHB_met_<zone>``, which
    EnergyPlus reports, and ``ATHB_saturated_<zone>``: the length of the timestep (``ZoneTimeStep``, h) if a setpoint
    is at a limit of ``temperature_range`` (where the bisection stops, the setpoint of the ATHB being out of it), and 0
    otherwise. It adds up those hours in the run periods of the weather file, out of their warm-up days and not in the
    sizing periods, as the API of EnergyPlus tells them (:attr:`saturated_hours`; before the self-audit of 2026-11-11,
    finding A7, they included the warm-up days and the sizing periods), and warns of them at the end of the simulation
    (:meth:`finish`, which :func:`accim.sim.energyplus_api.run_simulation` calls; in the processes of
    :func:`accim.run.run_ep`, the warning goes to their console, and the outputs keep the hours).

    :param zones: The zones, by their names in the EMS objects (``Block1_Zone1``...).
    :param athb_cooling_setpoint: The cooling setpoint of the ATHB_PMV.
    :param athb_heating_setpoint: The heating setpoint of the ATHB_PMV, lower than the cooling one.
    :param met: The metabolic rate of the occupants (met), without the adaptation, greater than 0; it warns out of
        0.8 to 4 met (ISO 7730:2025, section 4). It is not the activity level of the People objects (W/person, about
        104.8 W/person per met, :data:`MET_ACTIVITY_LEVEL`). None for that of the People object of each zone in each
        timestep: the value of its activity level schedule (the EMS sensor ``ATHB_Act_<zone>``, which
        :func:`apply_athb_setpoints` adds) divided by :data:`MET_ACTIVITY_LEVEL`, as the hooks of the SET read it
        (finding A4-2 of v04); the hook gives no setpoints to a zone in a timestep with an activity level of 0.
    :param air_speed: The relative air speed (m/s): for met > 1, the air speed of the zone plus 0.3·(met − 1)
        (:func:`relative_air_speed`); it warns above 1 m/s (ISO 7730:2025, section 4). None for the
        relative air speed of the air velocity schedule of the People object of each zone in each timestep (the EMS
        sensor ``ATHB_Vel_<zone>``), with the metabolic rate of the zone (``v_relative``, which rounds it to 3
        decimals). With the inputs of the People objects, the hook warns once of each zone whose metabolic rate or
        relative air speed is out of those ranges.
    :param clo: 'adaptive' (the default) for the clothing insulation of the behavioural adaptation, or the clothing
        insulation (clo), without it.
    :param tolerance_k: The largest width of the interval of the bisection (K): the setpoint is its middle.
    :param max_iterations: The largest number of iterations of the bisection.
    :param temperature_range: The range of the operative temperature of the setpoints (°C,
        :data:`ATHB_TEMPERATURE_RANGE`).
    :ivar setpoints: The last setpoints of each zone, ``{zone: (heating, cooling)}``, without the tolerance.
    :ivar saturated_hours: The hours of each zone in which a setpoint was at a limit of ``temperature_range``, in the
        run periods of the weather file out of their warm-up days, since the hook was made or prepared
        (:meth:`prepare`).
    :raises ValueError: If an argument is not valid (``met`` must be greater than 0).
    """

    #: The hook runs before the EMS programs (:func:`accim.run.run_ep` passes it as ``before_programs``)
    runs_before_programs = True
    #: The kind of the hook in the arguments that its model keeps (the argument ``kind`` of
    #: :mod:`accim.sim.ems.hook_arguments`; 1 and 2 are the hooks of the SET, :attr:`SetSetpointHook.kept_kind`)
    kept_kind: Optional[int] = 3

    def __init__(self, zones: Sequence[str], athb_cooling_setpoint: float = 0.5, athb_heating_setpoint: float = -0.5,
                 met: Optional[float] = 1.1, air_speed: Optional[float] = 0.1, clo: Any = 'adaptive',
                 tolerance_k: float = 0.1, max_iterations: int = 20,
                 temperature_range: Tuple[float, float] = ATHB_TEMPERATURE_RANGE):
        self.zones = [str(zone) for zone in zones]
        if not self.zones:
            raise ValueError('zones must name at least one zone.')
        self.athb_cooling_setpoint = _check_number('athb_cooling_setpoint', athb_cooling_setpoint)
        self.athb_heating_setpoint = _check_number('athb_heating_setpoint', athb_heating_setpoint)
        if not self.athb_heating_setpoint < self.athb_cooling_setpoint:
            raise ValueError(f'athb_heating_setpoint ({athb_heating_setpoint}) must be lower than '
                             f'athb_cooling_setpoint ({athb_cooling_setpoint}).')
        self.met = None if met is None else _check_number('met', met, 0.0)
        if self.met is not None and self.met <= 0:
            raise ValueError(f'met must be greater than 0, not {met!r}.')
        self.air_speed = None if air_speed is None else _check_number('air_speed', air_speed, 0.0)
        _warn_pmv_ranges(self.met, self.air_speed)
        if clo != 'adaptive':
            clo = _check_number('clo', clo, 0.0)
        self.clo = clo
        self.tolerance_k = _check_number('tolerance_k', tolerance_k, 0.0)
        if self.tolerance_k <= 0:
            raise ValueError('tolerance_k must be greater than 0.')
        if isinstance(max_iterations, bool) or not isinstance(max_iterations, int) or max_iterations < 1:
            raise ValueError(f'max_iterations must be a positive integer, not {max_iterations!r}.')
        self.max_iterations = max_iterations
        low, high = (_check_number('temperature_range', value) for value in temperature_range)
        if not low < high:
            raise ValueError(f'temperature_range must be (lower, higher), not {temperature_range!r}.')
        self.temperature_range = (low, high)
        self.setpoints: Dict[str, Tuple[float, float]] = {}
        self.saturated_hours: Dict[str, float] = {}
        #: With ``met`` or ``air_speed`` None, the schedules of the People objects of each zone (:func:`people_inputs`),
        #: which :func:`apply_athb_setpoints` sets
        self.people: Dict[str, dict] = {}
        # The zones whose inputs of the People objects are out of the ranges of ISO 7730, which the hook warns of once
        self._warned: set = set()

    def __repr__(self) -> str:
        return (f'AthbSetpointHook(zones={self.zones!r}, athb_cooling_setpoint={self.athb_cooling_setpoint}, '
                f'athb_heating_setpoint={self.athb_heating_setpoint}, met={self.met}, air_speed={self.air_speed}, '
                f'clo={self.clo!r})')

    def kept_arguments(self) -> Dict[str, Any]:
        """The arguments of the hook as its model keeps them (:mod:`accim.sim.ems.hook_arguments`, since accim 1.2.0),
        from which :meth:`from_model` makes the hook again: numbers by their names, with ``kind`` (:attr:`kept_kind`)
        and ``temperature_range`` as ``temperature_low`` and ``temperature_high``. Those that are None are not kept:
        the metabolic rate and the air speed that the hook reads from the People objects, and the clothing insulation
        of the behavioural adaptation (``clo='adaptive'``: the model keeps a clothing insulation only when one is
        given). The zones and the schedules of their People objects are not arguments: the model has them.
        """
        return {
            'kind': self.kept_kind,
            'athb_cooling_setpoint': self.athb_cooling_setpoint,
            'athb_heating_setpoint': self.athb_heating_setpoint,
            'met': self.met,
            'air_speed': self.air_speed,
            'clo': None if isinstance(self.clo, str) else self.clo,
            'tolerance_k': self.tolerance_k,
            'max_iterations': self.max_iterations,
            'temperature_low': self.temperature_range[0],
            'temperature_high': self.temperature_range[1],
        }

    @classmethod
    def _kept_to_arguments(cls, values: Mapping[str, Any]) -> Dict[str, Any]:
        """The arguments of the class that a model keeps (:meth:`kept_arguments`), as the class takes them; without the
        zones, which the model gives (:meth:`from_model`)."""
        clo = values.get('clo')
        return {
            'athb_cooling_setpoint': _kept_value(values, 'athb_cooling_setpoint'),
            'athb_heating_setpoint': _kept_value(values, 'athb_heating_setpoint'),
            'met': values.get('met'),
            'air_speed': values.get('air_speed'),
            'clo': 'adaptive' if clo is None else clo,
            'tolerance_k': _kept_value(values, 'tolerance_k'),
            'max_iterations': _kept_iterations(values),
            'temperature_range': (_kept_value(values, 'temperature_low'), _kept_value(values, 'temperature_high')),
        }

    @classmethod
    def from_model(cls, building) -> 'AthbSetpointHook':
        """Make again the hook of a model prepared by :func:`apply_athb_setpoints` (accim 1.2.0 or later), from the
        arguments that the model keeps (:mod:`accim.sim.ems.hook_arguments`, as :func:`modify_athb_setpoints` may have
        changed them) and its zones (those with the sensor ``ATHB_RH_<zone>``, with the schedules of their People
        objects when the hook reads the metabolic rate or the air speed from them): the hook that
        :func:`apply_athb_setpoints` returned, for the simulations of the model in another process or another day
        (``run_ep(backend='api')`` makes it so for each model of a folder). It does not change the model.

        :param building: The model (eppy).
        :return: The hook.
        :raises ValueError: If the model keeps no arguments, keeps those of another hook, has not the zones of the hook
            or the People objects whose inputs it reads, or the arguments are not valid (for instance, a heating
            setpoint of the ATHB that is not lower than the cooling one).
        """
        kind, values = _kept_hook_class(building, cls)
        keys = _kept_zones(building, 'ATHB_RH', 'apply_athb_setpoints')
        arguments = kind._kept_to_arguments(values)
        needed = [name for name in ('met', 'air_speed') if arguments.get(name) is None]
        people = _people_inputs(building, list(keys), needed, hook='the hook of the ATHB') if needed else {}
        hook = kind(list(keys), **arguments)
        hook.people = {zone: dict(item, key=keys[zone]) for zone, item in people.items()}
        return hook

    def _inputs(self, met: Optional[float], air_speed: Optional[float]) -> Tuple[float, float]:
        """The metabolic rate and the relative air speed given, or those of the hook."""
        met = self.met if met is None else float(met)
        air_speed = self.air_speed if air_speed is None else float(air_speed)
        for name, value in (('met', met), ('air_speed', air_speed)):
            if value is None:
                raise ValueError(f'The hook reads {name} from the People objects in each timestep: give it.')
        return met, air_speed

    def operative_temperatures(self, relative_humidity: float, t_running_mean: float, met: Optional[float] = None,
                               air_speed: Optional[float] = None) -> Tuple[float, float]:
        """The operative temperatures (°C) whose ATHB_PMV is the heating and the cooling setpoints of the ATHB, found by
        bisection (both at once), within the range of the temperatures (its limits, if the ATHB_PMV of the setpoint is
        out of it).

        :param relative_humidity: The relative humidity of the zone (%).
        :param t_running_mean: The running mean outdoor temperature (°C).
        :param met: The metabolic rate (met), instead of that of the hook (which it needs if the hook has none); and so
            ``air_speed``, the relative air speed (m/s).
        :return: (heating, cooling).
        """
        import numpy as np

        met, air_speed = self._inputs(met, air_speed)

        def athb(temperatures):
            return np.asarray(athb_pmv(temperatures, temperatures, air_speed, relative_humidity, met, t_running_mean,
                                       self.clo), dtype=float).reshape(2)

        return _bisect(athb, (self.athb_heating_setpoint, self.athb_cooling_setpoint), self.temperature_range,
                       self.tolerance_k, self.max_iterations)

    def zone_inputs(self, controller, zone: str) -> Optional[Tuple[float, float]]:
        """The metabolic rate (met) and the relative air speed (m/s) of a zone in a timestep: those of the hook, or
        those of the People object of the zone (see the class); None if a sensor has no value, or the activity level is
        0."""
        met, air_speed = self.met, self.air_speed
        if met is None:
            activity = controller.get(f"{_ATHB_PEOPLE_SENSORS['activity']}_{zone}")
            if activity is None or activity <= 0:
                return None
            met = activity / MET_ACTIVITY_LEVEL
        if air_speed is None:
            speed = controller.get(f"{_ATHB_PEOPLE_SENSORS['air_speed']}_{zone}")
            if speed is None or speed < 0:
                return None
            air_speed = relative_air_speed(speed, met)
        if (self.met is None or self.air_speed is None) and zone not in self._warned:
            if _warn_pmv_ranges(met if self.met is None else None, air_speed if self.air_speed is None else None,
                                f' in the zone {zone} (its People object)'):
                self._warned.add(zone)
        return met, air_speed

    def saturated(self, heating: float, cooling: float) -> bool:
        """True if a setpoint is at a limit of ``temperature_range`` (the bisection gives them exactly when the setpoint
        of the ATHB is out of the range)."""
        return heating in self.temperature_range or cooling in self.temperature_range

    def prepare(self) -> None:
        """Reset :attr:`saturated_hours` before a simulation (:func:`accim.sim.energyplus_api.run_simulation` calls it
        in the process of the simulation), and the zones warned of."""
        self.saturated_hours = {}
        self._warned = set()

    def finish(self) -> None:
        """Warn of the hours in which the setpoints were at a limit of ``temperature_range``, if any, after a simulation
        (:func:`accim.sim.energyplus_api.run_simulation` calls it)."""
        hours = {zone: value for zone, value in self.saturated_hours.items() if value > 0}
        if hours:
            warnings.warn(f'The setpoints of the ATHB were at a limit of temperature_range {self.temperature_range} °C '
                          f'(their ATHB_PMV setpoints are out of it) in '
                          + ', '.join(f'{zone}: {value:.2f} h' for zone, value in hours.items())
                          + ' (the outputs ATHB_saturated_<zone>): widen temperature_range, or check the setpoints and '
                            'the running mean outdoor temperature.', UserWarning, stacklevel=2)

    def __call__(self, controller, calling_point: str) -> None:
        if calling_point != _CALLING_POINT:
            return
        _check_before_programs(self, controller)
        t_running_mean = controller.get('RMOT')
        if controller.get(SIZING_DONE) is None:
            # While EnergyPlus sizes the systems, its running mean is 0: that of the EMS, which calculates it in each
            # timestep after the hook, the mean of the design day or 0 (accim.sim.ems.design_day_mean)
            t_running_mean = controller.get(DESIGN_DAY_MEAN) or t_running_mean
        for zone in self.zones:
            air, radiant, humidity = (controller.get(f'{prefix}_{zone}') for prefix in _SENSORS)
            known = None not in (t_running_mean, air, radiant, humidity)
            # The relative humidity that the hook read, with which verify_accim_simulation calculates its setpoints
            # again (0: the hook did not have the values of its sensors)
            controller.set(f'{HUMIDITY_PREFIX}{zone}', humidity if known else 0.0)
            if not known:
                _give_no_setpoints(controller, zone)
                continue
            inputs = self.zone_inputs(controller, zone)
            if inputs is None:
                # No setpoints of the hook (those of the ACCIS apply), and no hours at a limit (the output is summed)
                _give_no_setpoints(controller, zone)
                controller.set(f'{ATHB_SATURATED}_{zone}', 0.0)
                continue
            met, air_speed = inputs
            heating, cooling = self.operative_temperatures(humidity, t_running_mean, met, air_speed)
            self.setpoints[zone] = (heating, cooling)
            _give_setpoints(controller, zone, heating, cooling)
            step = controller.get('ZoneTimeStep') or 0.0
            saturated = self.saturated(heating, cooling)
            controller.set(f'{ATHB_SATURATED}_{zone}', step if saturated else 0.0)
            if saturated and _in_run_period(controller):
                self.saturated_hours[zone] = self.saturated_hours.get(zone, 0.0) + step
            controller.set(f'ATHB_PMV_{zone}', athb_pmv(air, radiant, air_speed, humidity, met, t_running_mean,
                                                        self.clo))
            controller.set(f'ATHB_clo_{zone}', athb_clo(met, t_running_mean) if self.clo == 'adaptive' else self.clo)
            controller.set(f'ATHB_met_{zone}', athb_met(met, t_running_mean))


def _model_zones(building, what: str, prefixes: Sequence[str], running_mean: bool) -> Dict[str, str]:
    """The zones of a model with the ACCIS of accim 1.0.0 or later, with full air-conditioning or in mixed mode
    (in which the windows follow the setpoints of the hook too, :mod:`accim.sim.ems.hook_setpoints`: decision of the
    author of 2026-11-24, before which the hooks needed full air-conditioning), with the key of the sensor of the
    operative temperature of each one, checked for the setpoints of a hook.

    :param what: The setpoints, for the messages ('the ATHB'...).
    :param prefixes: The prefixes of the sensors of the zones of the hooks, which the model must not have.
    :param running_mean: True if the hook needs the sensor RMOT of the ACCIS.
    :raises ValueError: If the model is not valid for the hook, or it has the changeover of a development version of
        accim (:func:`accim.sim.ems.mixed_mode_control.check_no_changeover`).
    """
    from accim.sim.ems.inputs import input_programs
    from accim.sim.ems.mixed_mode_control import check_no_changeover

    check_no_changeover(building)
    zones = list(input_programs(building))
    if not zones:
        raise ValueError(f'The setpoints of {what} need the ACCIS of accim 1.0.0 or later (the programs '
                         f'SetInputData_<zone>): add it with AddAccis or add_accis_to_idf first.')
    sensors = {str(s.Name).upper(): s for s in building.idfobjects['EnergyManagementSystem:Sensor']}
    actuators = {str(a.Name).upper() for a in building.idfobjects['EnergyManagementSystem:Actuator']}
    if running_mean and 'RMOT' not in sensors:
        raise ValueError('The model has no sensor RMOT (the running mean outdoor temperature of the ACCIS).')
    keys: Dict[str, str] = {}
    for zone in zones:
        missing = [name for name in (f'AHST_Act_{zone}', f'ACST_Act_{zone}') if name.upper() not in actuators]
        operative = sensors.get(f'{zone}_OpT'.upper())
        if missing or operative is None:
            raise ValueError(f'The zone {zone} has not the actuators of the setpoints and the sensor of the operative '
                             f'temperature of the ACCIS ({", ".join(missing) or zone + "_OpT"}).')
        if any(f'{prefix}_{zone}'.upper() in sensors for prefix in prefixes):
            raise ValueError(f'The model already has the setpoints of the ATHB or of the SET (the sensors '
                             f'ATHB_*_{zone} or SET_*_{zone}), which set the same thermostats.')
        keys[zone] = str(operative.OutputVariable_or_OutputMeter_Index_Key_Name)
    return keys


def _add_hook_objects(building, keys: Dict[str, str], sensors: Dict[str, str], outputs: Dict[str, str],
                      output_frequencies: Sequence[str], summed: Optional[Dict[str, str]] = None,
                      named: Optional[Dict[str, Tuple[str, str]]] = None) -> None:
    """Add to each zone the EMS sensors of a hook, and its global variables and averaged EMS output variables (and the
    summed ones of ``summed``, prefix -> units), with Output:Variable objects at the frequencies given, and the EMS
    objects with which the hook gives its setpoints to the ACCIS
    (:func:`accim.sim.ems.hook_setpoints.set_hook_setpoints_code`). Among those variables and outputs, that of the
    relative humidity that the hook reads in each timestep (``HookRH_<zone>``, %, since accim 1.2.0: see
    :mod:`accim.sim.ems.hook_setpoints`).

    The outputs of ``outputs`` and ``summed`` have the name of their EMS global variable, ``<prefix>_<zone>``. Those of
    ``named`` (output -> (prefix of its global variable, units), averaged; since 2026-12-23) have a name of their own,
    ``<output>_<zone>``, which can have spaces (the setpoints of the SET and the inputs of the SET as the hook used
    them, :data:`SET_SETPOINT_OUTPUTS` and :data:`SET_INPUT_OUTPUTS`); they come after those of ``outputs``."""
    from accim.sim.ems.hook_setpoints import set_hook_setpoints_code

    # (output, EMS global variable, units, type of data), without the zone
    kinds = [(prefix, prefix, units, 'Averaged') for prefix, units in outputs.items()]
    kinds += [(output, prefix, units, 'Averaged') for output, (prefix, units) in (named or {}).items()]
    kinds += [(prefix, prefix, units, 'Summed') for prefix, units in (summed or {}).items()]
    # The last one, so that the other variables and outputs of each zone keep their order
    kinds += [(HUMIDITY_PREFIX.rstrip('_'), HUMIDITY_PREFIX.rstrip('_'), '%', 'Averaged')]
    for zone, key in keys.items():
        for prefix, variable in sensors.items():
            building.newidfobject('EnergyManagementSystem:Sensor', Name=f'{prefix}_{zone}',
                                  OutputVariable_or_OutputMeter_Index_Key_Name=key,
                                  OutputVariable_or_OutputMeter_Name=variable)
        names = [f'{variable}_{zone}' for _, variable, _, _ in kinds]
        if names:
            building.newidfobject('EnergyManagementSystem:GlobalVariable',
                                  **{f'Erl_Variable_{n}_Name': name for n, name in enumerate(names, start=1)})
        for output, variable, units, kind in kinds:
            name = f'{output}_{zone}'
            building.newidfobject('EnergyManagementSystem:OutputVariable', Name=name,
                                  EMS_Variable_Name=f'{variable}_{zone}', Type_of_Data_in_Variable=kind,
                                  Update_Frequency='ZoneTimestep', Units=units)
            for frequency in output_frequencies:
                building.newidfobject('Output:Variable', Key_Value='*', Variable_Name=name,
                                      Reporting_Frequency=str(frequency).capitalize(), Schedule_Name='')
    set_hook_setpoints_code(building, list(keys))


def _set_named_outputs() -> Dict[str, Tuple[str, str]]:
    """The outputs of the hooks of the SET whose names are not those of their EMS global variables, as
    :func:`_add_hook_objects` takes them (``named``): the setpoints of the SET (:data:`SET_SETPOINT_OUTPUTS`, in °C of
    SET) and, after them, the inputs of the SET as the hook used them (:data:`SET_INPUT_OUTPUTS`)."""
    return {**{output: (prefix, 'C') for output, prefix in SET_SETPOINT_OUTPUTS.items()}, **SET_INPUT_OUTPUTS}


def apply_athb_setpoints(building, athb_cooling_setpoint: float = 0.5, athb_heating_setpoint: float = -0.5,
                         met: Optional[float] = 1.1, air_speed: Optional[float] = 0.1, clo: Any = 'adaptive',
                         output_frequencies: Optional[Sequence[str]] = None, tolerance_k: float = 0.1,
                         max_iterations: int = 20,
                         temperature_range: Tuple[float, float] = ATHB_TEMPERATURE_RANGE) -> AthbSetpointHook:
    """Prepare a model with the ACCIS (an output IDF of :class:`accim.sim.accis.AddAccis` or a model of
    :func:`accim.sim.accis.add_accis_to_idf`, with ``setpoint_type='temperature'``, with full air-conditioning or in
    mixed mode, in which the windows follow the setpoints of the hook: :mod:`accim.sim.ems.hook_setpoints`) for the
    setpoints of the ATHB (see the module), and return the hook that sets them.

    Its zones get the EMS sensors of their mean air temperature, mean radiant temperature and relative humidity
    (``ATHB_MAT_<zone>``, ``ATHB_MRT_<zone>`` and ``ATHB_RH_<zone>``), and the global variables and outputs
    ``ATHB_PMV_<zone>``, ``ATHB_clo_<zone>`` and ``ATHB_met_<zone>`` (averaged), ``ATHB_saturated_<zone>`` (the
    hours in which a setpoint is at a limit of ``temperature_range``, summed) and ``HookRH_<zone>`` (the relative
    humidity that the hook reads in each timestep, %, averaged, with which check 4 of
    :func:`accim.utils.verification.verify_accim_simulation` calculates the setpoints of the hook again), with
    Output:Variable objects at the
    frequencies given, and the program ``ApplyHookSetpoints_<zone>`` with which the hook gives its setpoints to the
    ACCIS (:mod:`accim.sim.ems.hook_setpoints`, run by ``RunACCIS_<zone>`` right after SetAST): the thermostats of the
    ACCIS (dual setpoints of the operative temperature) get them with the tolerance of the setpoints of the zone, as
    the adaptive setpoints, and the minimum and maximum of the setpoints, the hour counters (also those of the long-term
    discomfort) and the outputs of the setpoints of the zone (``Adaptive Cooling Setpoint Temperature_<zone>``, with and
    without the tolerance...) are those of the ATHB; the comfort temperature and the applicability limits stay those of
    the comfort standard of the zone. With ``met`` or ``air_speed`` None, the hook reads them from the People object of
    each zone in each timestep (see :class:`AthbSetpointHook`), and the zones get the EMS sensors of its activity level
    schedule (``ATHB_Act_<zone>``) or of its air velocity schedule (``ATHB_Vel_<zone>``). The model also keeps the
    arguments of the hook (since accim 1.2.0: the EMS program ``HookArguments``, which nothing runs,
    :mod:`accim.sim.ems.hook_arguments`), with which :func:`hook_from_model` and :func:`hook_from_file` make the hook
    again and which :func:`modify_athb_setpoints` changes. The model must be simulated
    with the backend of the Python API and the hook (``run_ep(backend='api')``, which makes the hook of each model
    from the arguments that it keeps; or ``run_ep(backend='api', hooks=[hook])``): without the hook (with the EMS
    backend, for instance), its setpoints are those of the ACCIS and the outputs of the ATHB are 0.

    :param building: The model (eppy), changed in place.
    :param met: The metabolic rate (met), or None for that of the People objects; and so ``air_speed``, the relative air
        speed (m/s), or None for that of the air velocity schedules of the People objects (finding A4-2 of v04).
    :param output_frequencies: The reporting frequencies of the outputs of the ATHB ('timestep', 'hourly'...); None
        (the default since task H4 of the review of accim 1.2.0, finding A4-3; ``('hourly',)`` before) for those of the
        EMS outputs of the model (those of the ACCIS), so that ``Table`` reads them with the other outputs.
    :return: The hook (:class:`AthbSetpointHook`), with the other arguments (see it: ``met`` greater than 0, warnings
        out of the ranges of ISO 7730:2025 of the metabolic rate and the air speed).
    :raises ValueError: If the model has no ACCIS of accim 1.0.0 or later, has already the objects of the ATHB or of
        the SET (:func:`apply_set_setpoints`), has not the People objects whose schedules the hook reads, or has EMS
        objects of its own whose names it cannot share with those of the hook (:mod:`accim.sim.ems.own_names`, since
        2026-12-29); or if an argument is not valid.
    """
    call = dict(locals())
    keys = _model_zones(building, 'the ATHB', _HOOK_SENSOR_PREFIXES, running_mean=True)
    needed = [name for name, value in (('met', met), ('air_speed', air_speed)) if value is None]
    people = _people_inputs(building, list(keys), needed, hook='the hook of the ATHB') if needed else {}
    hook = AthbSetpointHook(list(keys), athb_cooling_setpoint=athb_cooling_setpoint,
                            athb_heating_setpoint=athb_heating_setpoint, met=met, air_speed=air_speed, clo=clo,
                            tolerance_k=tolerance_k, max_iterations=max_iterations,
                            temperature_range=temperature_range)
    hook.people = {zone: dict(values, key=keys[zone]) for zone, values in people.items()}
    check_own_ems_names(building, lambda model: apply_athb_setpoints(**{**call, 'building': model}))
    _add_hook_objects(building, keys, _SENSORS, _OUTPUTS, _output_frequencies(building, output_frequencies),
                      summed=_SUMMED_OUTPUTS)
    _add_people_sensors(building, people, needed, prefixes=_ATHB_PEOPLE_SENSORS)
    # The model keeps the arguments of its hook, with which it can be made again (hook_from_model)
    _keep_arguments(building, hook)
    return hook


def zone_outputs(zone: str) -> List[str]:
    """The names of the outputs of the ATHB of a zone (the averaged ones, and ``ATHB_saturated_<zone>``)."""
    return [f'{prefix}_{zone}' for prefix in (*_OUTPUTS, *_SUMMED_OUTPUTS)]


def set_zone_outputs(zone: str) -> List[str]:
    """The names of the outputs of the hook of the SET of a zone (:func:`apply_set_setpoints`, with either method):
    its SET (``SET_<zone>``), the setpoints of the SET (``SET Heating Setpoint_<zone>`` and ``SET Cooling
    Setpoint_<zone>``, :data:`SET_SETPOINT_OUTPUTS`) and its hours with a setpoint at a limit of the range
    (``SETsaturated_<zone>``)."""
    return [f'{prefix}_{zone}' for prefix in (*_SET_OUTPUTS, *SET_SETPOINT_OUTPUTS, *_SET_SUMMED_OUTPUTS)]


def set_input_outputs(zone: str) -> List[str]:
    """The names of the outputs of a zone with the inputs of its SET as the hook of the SET used them
    (:func:`apply_set_setpoints` and :func:`apply_sun2026_setpoints`, since 2026-12-23; :data:`SET_INPUT_OUTPUTS`), in
    the order of the arguments of :func:`standard_effective_temperature`: ``SET Input Air Temperature_<zone>`` and
    ``SET Input Mean Radiant Temperature_<zone>`` (°C), ``SET Input Air Speed_<zone>`` (m/s), ``SET Input Relative
    Humidity_<zone>`` (%), ``SET Input Metabolic Rate_<zone>`` (met), ``SET Input Clothing Insulation_<zone>`` (clo)
    and ``SET Input Posture_<zone>`` (1, 'sitting'; 2, 'standing'). With their values of a timestep, that function
    gives ``SET_<zone>`` again (where the posture is 0, the hook has not calculated the SET of the zone yet, and all
    of them are 0)."""
    return [f'{output}_{zone}' for output in SET_INPUT_OUTPUTS]


# The standard effective temperature (SET), proposal A6 -------------------------------------------------------------

def standard_effective_temperature(air_temperature, mean_radiant_temperature, air_speed, relative_humidity, met, clo,
                                   position: str = 'standing'):
    """The standard effective temperature (SET, °C) of pythermalcomfort (``pythermalcomfort.models.set_tmp``, 4.8.1,
    Gagge et al., 1986): the temperature of an imaginary environment at 50 % of relative humidity, with an air speed
    below 0.1 m/s and the mean radiant temperature equal to the air temperature, in which the total heat loss from the
    skin of an imaginary occupant is the same as in the actual environment with the actual clothing and activity. It is
    calculated without the limits of the inputs of pythermalcomfort (``limit_inputs=False``, which would give NaN out of
    10 < tdb < 40 °C, 10 < tr < 40 °C, 0 < v < 2 m/s, 1 < met < 4 and 0 < clo < 1.5) and without rounding.

    :param air_temperature: The air temperature (°C), a number or an array.
    :param mean_radiant_temperature: The mean radiant temperature (°C).
    :param air_speed: The air speed (m/s).
    :param relative_humidity: The relative humidity (%).
    :param met: The metabolic rate (met).
    :param clo: The clothing insulation (clo).
    :param position: 'standing' (the default of pythermalcomfort) or 'sitting'.
    :return: The SET (a number, or an array for arrays).
    :raises ImportError: If pythermalcomfort is not installed.

    Since 2026-12-10, accim calculates it with the function of the two-node model that ``set_tmp`` itself calls for
    each set of inputs (``_gagge_two_nodes_optimized`` of ``pythermalcomfort.models.two_nodes_gagge``, which numba
    compiles), with the vapour pressure of the air calculated as ``two_nodes_gagge`` does and with the arguments that
    ``set_tmp`` gives it (:func:`_two_node_set`): the SET is the same number, bit by bit, and a call takes about a
    seventh of the time (measured that day in the development environment of accim 1.2.0, with pythermalcomfort 4.8.1:
    30 µs instead of 208 µs for the two temperatures of a step of the bisection of the hooks, since ``set_tmp``
    validates its inputs twice and makes a ``numpy.vectorize`` of that function in each call, which took nine tenths
    of its time). That function is not part of the interface of pythermalcomfort, so the first SET of each process
    compares it with ``set_tmp`` in five sets of inputs (:data:`_SET_CHECKS`), and accim uses it only if they are
    equal; otherwise, or with the environment variable :data:`SET_TMP_VARIABLE`, every SET is that of ``set_tmp``,
    as before (with a warning, unless it is the variable that asks for it). So is that of the inputs that are not
    numbers or arrays of numpy of numbers (a list, None) and of the postures other than those two, with the checks
    and the errors of ``set_tmp``.
    """
    global _SET_FUNCTION
    # In every call, as when every SET was that of set_tmp: without pythermalcomfort, the error that says how to
    # install it
    _set_tmp()
    if _SET_FUNCTION is None:
        _SET_FUNCTION = _choose_set_function()
    result = _SET_FUNCTION(air_temperature, mean_radiant_temperature, air_speed, relative_humidity, met, clo, position)
    try:
        return float(result)
    except TypeError:
        return result


#: The environment variable with which accim calculates every SET with ``set_tmp`` of pythermalcomfort itself (with any
#: value but '' and '0') instead of with the function of its two-node model
#: (:func:`standard_effective_temperature`); the processes of the simulations inherit it
SET_TMP_VARIABLE = 'ACCIM_SET_TMP'
#: The arguments that ``set_tmp`` of pythermalcomfort 4.8.1 gives, through ``two_nodes_gagge``, to the function of its
#: two-node model besides the inputs of the SET: before the posture, the external work (met), the body surface area
#: (m²) and the atmospheric pressure (Pa), the defaults of ``set_tmp``; after it, whether the SET is that of the
#: cooling effect (it is not), and the maximum skin blood flow, the maximum sweating rate and the maximum skin
#: wettedness (False: that of the model), the defaults of ``two_nodes_gagge``. With the types of those defaults, so
#: that numba runs the function that it has compiled for ``set_tmp``
_TWO_NODE_ARGUMENTS = ((0.0, 1.8258, 101325), (False, 90, 500, False))
#: The postures with which accim calls the function of the two-node model itself: the two of the hooks, which
#: ``set_tmp`` gives it as they are. ``set_tmp`` refuses the postures that are not its own, and takes one more
#: ('standing, forced convection'), its own in another case and arrays of them: with those, the SET is that of
#: ``set_tmp`` (:func:`_two_node_set`)
_TWO_NODE_POSITIONS = ('sitting', 'standing')
#: The inputs with which the first SET of a process compares that of the function of the two-node model with that of
#: ``set_tmp`` (:func:`_choose_set_function`): the air temperature, the mean radiant temperature, the air speed, the
#: relative humidity, the metabolic rate, the clothing insulation and the posture; with the arrays of two temperatures
#: of the bisection of the hooks (the tuples: with the mean radiant temperature of the zone, and with that of the air
#: and the air speed of each setpoint) and with numbers, standing and sitting, from a cold environment to a hot and
#: humid one (where the skin wettedness is at its maximum), and below and above the 0.85 met of the convective
#: coefficient of the activity
_SET_CHECKS = (
    ((18.0, 31.0), 26.5, 0.137, 45.0, 1.06, 0.5, 'standing'),
    ((20.5, 29.5), (20.5, 29.5), (0.1, 0.9), 62.0, 1.3, 1.0, 'sitting'),
    (24.3, 25.1, 0.2, 55.0, 1.1, 0.74, 'sitting'),
    ((36.0, 41.0), 38.0, 0.4, 85.0, 2.0, 0.3, 'standing'),
    ((5.0, 12.0), 8.0, 0.05, 30.0, 0.8, 1.4, 'sitting'),
)
#: The function with which :func:`standard_effective_temperature` calculates the SET in this process: None until its
#: first SET, which chooses it (:func:`_choose_set_function`)
_SET_FUNCTION = None


def _set_tmp():
    """``set_tmp`` of pythermalcomfort.

    :raises ImportError: If pythermalcomfort is not installed, with how to install it.
    """
    try:
        from pythermalcomfort.models import set_tmp
    except ImportError as error:
        raise ImportError('The setpoints of the SET need pythermalcomfort (4.8 or later, Python 3.11 or later): '
                          'install it with pip install accim[comfort] (or pip install pythermalcomfort).') from error
    return set_tmp


@functools.lru_cache(maxsize=None)
def _unlimited(set_tmp) -> dict:
    """The arguments with which a ``set_tmp`` of pythermalcomfort gives the SET out of the ranges of the inputs of
    ASHRAE 55: ``limit_inputs=False`` for the versions that give NaN there unless they are told not to
    (``limit_inputs`` is True by default); none for the later ones, in which that argument is deprecated or missing."""
    argument = inspect.signature(set_tmp).parameters.get('limit_inputs')
    return {'limit_inputs': False} if argument is not None and argument.default is True else {}


def _set_tmp_set(air_temperature, mean_radiant_temperature, air_speed, relative_humidity, met, clo, position):
    """The SET (°C) of ``set_tmp`` of pythermalcomfort, without the limits of its inputs and without rounding (see
    :func:`standard_effective_temperature`).

    :raises ImportError: If pythermalcomfort is not installed.
    """
    set_tmp = _set_tmp()
    return set_tmp(tdb=air_temperature, tr=mean_radiant_temperature, v=air_speed, rh=relative_humidity, met=met,
                   clo=clo, position=position, round_output=False, **_unlimited(set_tmp)).set


def _two_node_functions():
    """The function of the two-node model of pythermalcomfort that ``set_tmp`` calls for each set of inputs, through
    ``two_nodes_gagge`` (``_gagge_two_nodes_optimized`` of ``pythermalcomfort.models.two_nodes_gagge``, 4.8.1), and
    that of the saturation vapour pressure with which ``two_nodes_gagge`` calculates the vapour pressure of the air
    (``pythermalcomfort.psychrometrics.p_sat_torr``); None if this pythermalcomfort does not have them there."""
    try:
        # The module: pythermalcomfort.models gives its function the same name, two_nodes_gagge
        module = importlib.import_module('pythermalcomfort.models.two_nodes_gagge')
        psychrometrics = importlib.import_module('pythermalcomfort.psychrometrics')
    except ImportError:
        return None
    functions = (getattr(module, '_gagge_two_nodes_optimized', None), getattr(psychrometrics, 'p_sat_torr', None))
    return functions if all(callable(function) for function in functions) else None


def _are_numbers(*values) -> bool:
    """True if every value is a number of Python or of numpy, or an array of numpy of them that is not empty: the
    inputs with which the function of the two-node model gets what ``set_tmp`` would give it (:func:`_two_node_set`).
    Not booleans, None, strings, lists and so on, which ``set_tmp`` takes or refuses with its own checks; nor the
    floating point numbers of numpy that are not of 32 or 64 bits and the whole numbers of Python that do not fit in
    64 bits, which ``set_tmp`` refuses (measured with pythermalcomfort 4.8.1 and numba 0.68.1)."""
    import numpy as np

    for value in values:
        if isinstance(value, (np.ndarray, np.floating, np.integer)):
            kind = value.dtype.kind
            if not value.size or not (kind in 'iu' or (kind == 'f' and value.dtype.itemsize in (4, 8))):
                return False
        elif isinstance(value, (bool, np.bool_)) or not isinstance(value, (float, int)):
            return False
        elif isinstance(value, int) and not -2 ** 63 <= value < 2 ** 64:
            return False
    return True


def _two_node_set(functions, air_temperature, mean_radiant_temperature, air_speed, relative_humidity, met, clo,
                  position):
    """The SET (°C) of the function of the two-node model of pythermalcomfort (:func:`_two_node_functions`), called
    for each set of inputs as ``set_tmp`` does through ``two_nodes_gagge`` and ``numpy.vectorize``, without what they
    do in each call besides it (see :func:`standard_effective_temperature`): the inputs are broadcast, each one is
    given as a number of Python (as ``numpy.vectorize`` does), and the vapour pressure of the air (torr) is calculated
    with numpy from the arrays of the call, as ``two_nodes_gagge`` does (the exponential of numpy for an array need
    not be, bit by bit, that of ``math`` for each of its numbers).

    That is so with the inputs of the hooks: numbers and arrays of numbers (:func:`_are_numbers`) and the postures of
    :data:`_TWO_NODE_POSITIONS`. With any other input (a list, None, a posture that ``set_tmp`` refuses or takes
    otherwise), the SET is that of ``set_tmp`` (:func:`_set_tmp_set`), with its checks and its errors.

    :param functions: The two functions of :func:`_two_node_functions`.
    :return: The SET: a number, or an array for arrays.
    """
    import numpy as np

    if not (isinstance(position, str) and position in _TWO_NODE_POSITIONS
            and _are_numbers(air_temperature, mean_radiant_temperature, air_speed, relative_humidity, met, clo)):
        return _set_tmp_set(air_temperature, mean_radiant_temperature, air_speed, relative_humidity, met, clo, position)
    two_nodes, p_sat_torr = functions
    air_temperature = np.asarray(air_temperature, dtype=float)
    vapor_pressure = np.asarray(relative_humidity) * p_sat_torr(air_temperature) / 100
    inputs = np.broadcast(air_temperature, mean_radiant_temperature, air_speed, met, clo, vapor_pressure)
    before, after = _TWO_NODE_ARGUMENTS
    values = [two_nodes(float(tdb), float(tr), float(v), float(m), float(c), float(p), *before, position, *after)[0]
              for tdb, tr, v, m, c, p in inputs]
    return values[0] if not inputs.shape else np.array(values, dtype=float).reshape(inputs.shape)


def _choose_set_function():
    """The function with which a process calculates the SET (:func:`standard_effective_temperature`): that of the
    two-node model of pythermalcomfort (:func:`_two_node_set`) if its SET is that of ``set_tmp``, bit by bit, with the
    inputs of :data:`_SET_CHECKS`; else, ``set_tmp`` itself (:func:`_set_tmp_set`), with a warning: when
    pythermalcomfort does not have that function where 4.8.1 does, when it does not take those arguments, or when its
    SET differs. With the environment variable :data:`SET_TMP_VARIABLE`, ``set_tmp`` itself, without the comparison.

    :raises ImportError: If pythermalcomfort is not installed.
    """
    import numpy as np

    if os.environ.get(SET_TMP_VARIABLE, '0') not in ('', '0'):
        return _set_tmp_set
    checks = [tuple(np.array(value) if isinstance(value, tuple) else value for value in inputs)
              for inputs in _SET_CHECKS]
    # The SET of set_tmp first: without pythermalcomfort, its error
    expected = [_set_tmp_set(*inputs) for inputs in checks]
    functions = _two_node_functions()
    if functions is None:
        problem = 'this pythermalcomfort does not have it where pythermalcomfort 4.8.1 does'
    else:
        two_node_set = functools.partial(_two_node_set, functions)
        try:
            found = [two_node_set(*inputs) for inputs in checks]
        except Exception as error:  # noqa: BLE001 (that of another pythermalcomfort can take other arguments)
            problem = (f'it failed with the arguments of that of pythermalcomfort 4.8.1 '
                       f'({type(error).__name__}: {error})')
        else:
            if all(np.array_equal(one, other) for one, other in zip(found, expected)):
                return two_node_set
            problem = 'its SET was not that of set_tmp with the inputs with which accim compares them'
    import pythermalcomfort

    warnings.warn(f'accim calculates the SET with set_tmp of pythermalcomfort '
                  f'{getattr(pythermalcomfort, "__version__", "")} in every call, and not with the function of its '
                  f'two-node model that set_tmp calls, with which it calculates the same SET in about a seventh of '
                  f'the time: {problem}. The setpoints and the results are the same; the hooks that calculate the '
                  f'SET by bisection in each timestep take longer.', UserWarning, stacklevel=3)
    return _set_tmp_set


def _occupant_set_and_air_speed(hook, air_temperature, mean_radiant_temperature, air_speed, relative_humidity, met,
                                clo, position: str):
    """The SET of the occupants of a zone (°C, a number or an array) for a hook of the SET
    (:class:`SetSetpointHook`; the index of the hook, with the hooks of other indices), and the air speed (m/s) with
    which it is calculated: the SET of :func:`standard_effective_temperature` with their air speed, or, with
    ``air_speed_heating``, that of the occupants who have the air speed of their fans only when they need it: the SET
    with the air speed of the heating setpoint (:meth:`SetSetpointHook.heating_air_speed`) while it is not above the
    cooling setpoint of the SET of the hook, and the SET with ``air_speed``, that of the fans, when it is.

    :return: (the SET, the air speed of that SET): numbers, or arrays for arrays (the air speed, as it was given
        without ``air_speed_heating``).
    """
    if hook.air_speed_heating is None:
        # The index of the hook: the SET, or that of the hooks of other indices (the PMV of PmvSetpointHook)
        return (hook._index(air_temperature, mean_radiant_temperature, air_speed, relative_humidity, met, clo,
                            position), air_speed)
    import numpy as np

    still = hook.heating_air_speed(air_speed)
    without_fans = np.asarray(standard_effective_temperature(
        air_temperature, mean_radiant_temperature, still, relative_humidity, met, clo, position), dtype=float)
    warm = without_fans > hook.set_cooling_setpoint
    result = without_fans
    speed = np.broadcast_to(np.asarray(still, dtype=float), without_fans.shape)
    if warm.any():
        with_fans = np.asarray(standard_effective_temperature(
            air_temperature, mean_radiant_temperature, air_speed, relative_humidity, met, clo, position), dtype=float)
        result = np.where(warm, with_fans, without_fans)
        speed = np.where(warm, air_speed, still)
    if result.ndim == 0:
        return float(result), float(speed)
    return result, speed


def _occupant_set(hook, air_temperature, mean_radiant_temperature, air_speed, relative_humidity, met, clo,
                  position: str):
    """The SET of the occupants of a zone (°C, a number or an array) for a hook of the SET: that of
    :func:`_occupant_set_and_air_speed`, without the air speed."""
    return _occupant_set_and_air_speed(hook, air_temperature, mean_radiant_temperature, air_speed, relative_humidity,
                                       met, clo, position)[0]


class SetSetpointHook:
    """The hook of the backend of the Python API of EnergyPlus that sets the setpoints of the operative temperature of
    the standard effective temperature (SET) in the zones of a model with the ACCIS; :func:`apply_set_setpoints`
    prepares the model and returns it (proposal A6, and tasks G3 and F1 of the review of accim 1.2.0).

    The setpoints are the operative temperatures whose SET (with the air temperature and the mean radiant temperature
    equal to them, :func:`standard_effective_temperature`, which grows with them) is ``set_heating_setpoint`` and
    ``set_cooling_setpoint``, found by bisection within ``temperature_range`` and to ``tolerance_k``
    (:meth:`operative_temperatures`); with the metabolic rate, the clothing insulation, the air speed and the posture of
    the hook, they depend on the relative humidity of the zone only. At the beginning of each timestep before the EMS
    programs (as :class:`AthbSetpointHook`, :attr:`runs_before_programs`), the hook gives them, for the relative humidity
    of each zone in the last system timestep of the previous timestep (the sensor ``SET_RH_<zone>``), to the ACCIS as
    the limits of the comfort band
    (:mod:`accim.sim.ems.hook_setpoints`: the thermostats get them with the tolerance of the setpoints of the zone, and
    the minimum and maximum of the setpoints, the hour counters and the outputs of the setpoints of the zone follow
    them).
    With ``method``:

    - ``'table'`` (the default): the setpoints of each relative humidity from 0 to 100 % (every 1 %) are calculated when
      the hook is made, and interpolated linearly in each timestep (:meth:`setpoints_of_humidity`), so no setpoint is
      calculated in the callbacks of EnergyPlus (0.04 s to make the hook since 2026-12-10, when accim calculates
      the SET with the function of the two-node model of pythermalcomfort, :func:`standard_effective_temperature`,
      and 0.25 s with ``set_tmp``; besides the 3 to 4 s of the first SET of a process, those of importing
      pythermalcomfort).
    - ``'bisection'``: the setpoints are calculated by bisection in each timestep (about ten SET for each zone: with
      ``tr_mode='zone'`` and a tolerance of 0.05 K, 13 SET of two temperatures, which take 0.4 ms for each zone and
      timestep since 2026-12-10 and took 3.0 ms until then, with ``set_tmp`` and the bisection with arrays of numpy:
      :func:`standard_effective_temperature` and :func:`_bisect`).

    With either method, the hook reports in each timestep (the outputs of the index and of its setpoints, as those of
    the setpoints based on the PMV of :mod:`accim.sim.pmv_index`):

    - the SET of each zone, the global variable ``SET_<zone>``, which EnergyPlus reports: one SET of numbers for each
      zone and timestep (:meth:`zone_set`; two with ``air_speed_heating``, in the timesteps in which the zone is
      warm), from the values of its sensors ``SET_MAT_<zone>``, ``SET_MRT_<zone>`` and
      ``SET_RH_<zone>`` (its mean air temperature of the previous timestep, its relative humidity of the last system
      timestep of the previous timestep, and the mean radiant temperature that EnergyPlus has calculated for the
      timestep itself: measured on 2026-11-12 and 2026-11-19, ``tests/core/test_people_set_inputs.py``), with the
      inputs of the occupants of the hook. With ``method='table'``, since 2026-12-23 (until then, the hook did not
      calculate the SET in the callbacks with it, and that of the zones was calculated after the simulation,
      :func:`set_of_results`); the mean radiant temperature is that of the zone also with ``tr_mode='equal_air'``;
    - the setpoints of the SET, ``SET Heating Setpoint_<zone>`` and ``SET Cooling Setpoint_<zone>`` (°C of SET, the
      global variables ``SET_H_SP_<zone>`` and ``SET_C_SP_<zone>``, :data:`SET_SETPOINT_OUTPUTS`; since 2026-12-23):
      ``set_heating_setpoint`` and ``set_cooling_setpoint``, the same numbers in every timestep in which the hook
      runs, so that the results of a simulation have the SET of each zone and the band within which the hook keeps it
      (the setpoints of the operative temperature whose SET they are, which change with the humidity and the other
      inputs, are the outputs of the setpoints of the zone of the ACCIS, ``Adaptive Heating Setpoint
      Temperature_<zone>``...);
    - the inputs of the SET of each zone as the hook used them (:data:`SET_INPUT_OUTPUTS`, :func:`set_input_outputs`;
      since 2026-12-23): ``SET Input Air Temperature_<zone>`` and ``SET Input Mean Radiant Temperature_<zone>`` (°C:
      those that its sensors read), ``SET Input Air Speed_<zone>`` (m/s), ``SET Input Relative Humidity_<zone>`` (%:
      that which its sensor read), ``SET Input Metabolic Rate_<zone>`` (met) and ``SET Input Clothing
      Insulation_<zone>`` (clo), those of the hook or those that it read from the People object of the zone (with
      ``air_speed_heating``, the air speed of the two with which the SET of the zone was calculated), and ``SET Input
      Posture_<zone>`` (1, 'sitting'; 2, 'standing'). The hook sets the seven with ``SET_<zone>``, so
      :func:`standard_effective_temperature` of the outputs of a timestep is the SET of the zone that the model
      reports in it (the same number in the simulations measured on 2026-12-23; at hourly frequency the outputs are
      means, and the SET of the means is not the mean of the SET). In the timesteps in which the hook calculates no
      SET of the zone (without the value of a sensor, or with an activity level or a clothing insulation of the
      dynamic model of 0), the seven keep their values, as ``SET_<zone>`` does, and until the first SET of each
      environment they are 0 (the posture too, which is 1 or 2 afterwards). ``HookRH_<zone>``, the relative humidity
      that the hook reads in every timestep (:mod:`accim.sim.ems.hook_setpoints`), is not one of them: it changes
      in the timesteps without a SET too.

    ``set_tmp`` of pythermalcomfort is compiled by numba: in the development
    environment of accim 1.2.0 (Python 3.14.3, numba 0.68.1, pythermalcomfort 4.8.1, EnergyPlus 25.1), its first
    call in a process stopped it with an access violation (exit code -1073741819) when the library of the API of
    EnergyPlus had been loaded in the process before, inside a callback or not, and worked when it was made before
    loading the library, after which it also works in the callbacks (the review of 1.2.0 ran it inside the callbacks
    with Python 3.12 and numba 0.68.1 without such a call; with NUMBA_DISABLE_JIT=1, pythermalcomfort 4.8.1 fails).
    So :func:`accim.sim.energyplus_api.run_simulation` calls :meth:`prepare` in the process of the simulation before
    it loads the library. The first call compiles the functions of pythermalcomfort the first time (16 s with an
    empty cache of numba in that environment: 13.6 s to import pythermalcomfort and 2.3 s for the first SET; 7 s in
    that of the review), which numba keeps in its cache on disk for the next processes.

    With ``method='bisection'`` (task F1 of block F), the inputs can also be those of the zones in each timestep:

    - ``met``, ``clo`` and ``air_speed`` None: the hook reads them from the People object of each zone, with the EMS
      sensors that :func:`apply_set_setpoints` and :func:`apply_sun2026_setpoints` add: the activity level of its
      schedule (``SET_Act_<zone>``, W/person) divided by :data:`MET_ACTIVITY_LEVEL`; its clothing insulation schedule
      (``SET_Clo_<zone>``), or, with the dynamic clothing model of ASHRAE 55 of EnergyPlus, the clothing insulation of
      that model (``SET_CloValue_<zone>``, the output Zone Thermal Comfort Clothing Value of its occupants, that of the
      previous timestep), as its Clothing Insulation Calculation Method says (:attr:`clothing_sources`; with
      CalculationMethodSchedule, the value of its calculation method schedule, ``SET_CloMethod_<zone>``, chooses one);
      and its air velocity schedule (``SET_Vel_<zone>``). The schedules are those of the timestep. With ``position``
      None, the posture is then that of the metabolic rate of each timestep. The work efficiency of the People objects
      is not read: the external work of the SET is 0, as in the SET of the hook with its own inputs.
    - ``tr_mode='zone'``: the mean radiant temperature is that of the zone (the sensor ``SET_MRT_<zone>``, that of the
      timestep itself), and the unknown of the bisection is the air temperature (:meth:`inverted_temperatures`); the
      hook gives the ACCIS, whose thermostats control the operative temperature, the operative temperatures (air
      temperature + mean radiant temperature)/2 of the air temperatures found (:meth:`operative_temperatures`; decision
      of the author of 2026-11-10 in ``notes/decisions.md``). ``temperature_range`` is the range of those setpoints, as
      with ``'equal_air'``: the bisection looks for the air temperatures from 2·low − MRT to 2·high − MRT (the decision
      of the author of 2026-11-18; until then, from low to high, so that where the mean radiant temperature of a zone
      was high, the air temperature whose SET is the heating setpoint of the SET could be below 10 °C and the heating
      setpoint was then (10 + MRT)/2, above that of the SET). With ``'equal_air'`` (the default), the mean radiant
      temperature is the air temperature and the temperatures found are the setpoints, as above.

    With ``air_speed_heating`` (None by default; the question of the validation study of F3, decided on 2026-11-13 in
    ``notes/decisions.md``), the air speed of the hook, or that of the People objects, is the one that the occupants
    can have with the fans that they control, and they have it only when they need it: the cooling setpoint is
    inverted with that air speed and the heating setpoint with ``air_speed_heating`` (0.1 m/s for still air; the lower
    of both, in the timesteps in which the air speed is below it: :meth:`heating_air_speed`), and the SET of each zone
    (the output ``SET_<zone>``, :meth:`zone_set` and :func:`set_of_results`) is that with ``air_speed_heating`` while
    it is not above the cooling setpoint of the SET, and that with the air speed of the fans when it is (the occupants
    turn their fans on when they are warm). Without it, one air speed converts both setpoints: with 1.1 met, 0.5 clo
    and 50 % of relative humidity, the setpoints of 19.09 and 28.18 °C of the SET are 20.1 and 28.9 °C at 0.1 m/s and
    23.9 and 32.5 °C at 1.2 m/s, so a schedule of fans raises the heating setpoint by almost 4 K, the heating can work
    in their hours, and the SET of a zone at 22 °C is 16.7 °C (below the band of the causal SET model) instead of 21.1.

    The setpoints out of ``temperature_range`` are its limits (the bisection gives them when the SET of a setpoint is
    out of the range; with ``tr_mode='zone'``, when the air temperature is at a limit of its range): with either
    method, the hook reports in each timestep whether a setpoint of a zone is at a limit (``SETsaturated_<zone>``, the
    length of the timestep in hours or 0, summed: :data:`SET_SATURATED`), adds the hours of the run periods to
    :attr:`saturated_hours` and warns of them at the end of the simulation (:meth:`finish`), as the hook of the ATHB
    (task A6 of the review of accim 1.2.0, finding A4-1 of v04). With 1.0 clo, 1.1 met and 0.1 m/s, for instance, the
    heating setpoint of the SET of 19 °C is 15.8 °C (40 % of relative humidity), and a range from 16 °C gives 16 °C.

    The SET of pythermalcomfort is that of the code of ASHRAE 55: it takes the air speed as at least 0.1 m/s, and above
    0.85 met its convective heat transfer coefficient is at least 5.66·(met − 0.85)^0.39, larger than that of the air
    speed, 8.6·v^0.53, below about 0.16 m/s at 1.1 met and 0.21 m/s at 1.2 met (pythermalcomfort 4.8.1,
    ``models/two_nodes_gagge.py``): the setpoints do not change with air speeds below those (with 50 % of relative
    humidity, 0.5 clo and setpoints of 21 and 27 °C of the SET, the same with 0.05, 0.1 and 0.15 m/s at 1.1 met, and up
    to 0.2 m/s at 1.2 met). The posture changes the radiative area of the body (0.70 sitting, 0.73 standing): with those
    inputs, the setpoints sitting are 0.004 to 0.008 K (heating) and 0.05 K (cooling) above those standing. The SET of a
    zone weighs its air and mean radiant temperatures with its convective and radiative coefficients, not equally as
    the operative temperature of its thermostat: at the setpoints of those inputs (1.1 met, sitting), with the mean
    radiant temperature 3 K above or below the air temperature, the SET of the zone is up to 0.10 K (heating) and 0.07
    K (cooling) away from its setpoint.

    The model keeps the arguments of the hook (since accim 1.2.0: :func:`apply_set_setpoints` writes
    :meth:`kept_arguments` in the model, :mod:`accim.sim.ems.hook_arguments`), so the hook of a model can be made again
    from it (:meth:`from_model`, :func:`hook_from_model`, :func:`hook_from_file`) and its arguments changed in the model
    (:func:`modify_set_setpoints`, which the parametric module uses).

    :param zones: The zones, by their names in the EMS objects.
    :param set_cooling_setpoint: The cooling setpoint of the SET (°C).
    :param set_heating_setpoint: The heating setpoint of the SET (°C), lower than the cooling one.
    :param met: The metabolic rate of the occupants (met); out of 1 to 4 met (the limits of pythermalcomfort), it warns.
        None (``method='bisection'`` only) for that of the People object of each zone in each timestep.
    :param clo: The clothing insulation (clo); out of 0 to 1.5 clo, it warns. None for that of the People objects.
    :param air_speed: The air speed (m/s); out of 0 to 2 m/s, it warns. None for that of the People objects.
    :param position: 'sitting' or 'standing' (the posture of the SET of pythermalcomfort); None (the default) for
        'sitting' with a metabolic rate of 1.2 met or less (sedentary occupants), and 'standing' above it.
    :param tolerance_k: The largest width of the interval of the bisection (K).
    :param max_iterations: The largest number of iterations of the bisection.
    :param temperature_range: The range of the setpoints of the operative temperature (°C,
        :data:`SET_TEMPERATURE_RANGE`), within which the bisection looks for them (with ``tr_mode='zone'``, for their
        air temperatures, from 2·low − MRT to 2·high − MRT); the setpoints out of it are its limits.
    :param method: 'table' (the default) or 'bisection' (:data:`SET_METHODS`).
    :param tr_mode: 'equal_air' (the default) or 'zone' (:data:`TR_MODES`; 'zone' with ``method='bisection'`` only).
    :param clothing_sources: The clothing insulation of each zone, with ``clo`` None: ``{zone: 'schedule'}`` (its
        clothing insulation schedule, the default), ``'dynamic'`` (the dynamic clothing model) or ``'method'`` (one of
        them, as the calculation method schedule says).
    :param air_speed_heating: The air speed of the heating setpoint (m/s; out of 0 to 2 m/s, it warns), for the fans
        that the occupants control (see above); None (the default) for the air speed of the cooling setpoint.
    :ivar setpoints: The last setpoints of each zone, ``{zone: (heating, cooling)}``, without the tolerance.
    :ivar saturated_hours: The hours of each zone in which a setpoint was at a limit of ``temperature_range``, in the
        run periods of the weather file out of their warm-up days, since the hook was made or prepared
        (:meth:`prepare`).
    :ivar keys: The key of each zone in the outputs of EnergyPlus (``{'Block1_Zone1': 'Block1:Zone1'}``), which
        :func:`apply_set_setpoints` sets and :func:`set_of_results` uses.
    :ivar people: With ``met``, ``clo`` or ``air_speed`` None, the schedules of the People objects of each zone
        (:func:`people_inputs`), which :func:`apply_set_setpoints` and :func:`apply_sun2026_setpoints` set and with
        which :func:`set_of_results` reads the inputs of the occupants from the results.
    :raises ImportError: If pythermalcomfort is not installed.
    """

    #: The hook runs before the EMS programs (:func:`accim.run.run_ep` passes it as ``before_programs``)
    runs_before_programs = True
    #: The prefixes of the global variables and outputs of each zone with its index (the SET) and with its hours with a
    #: setpoint at a limit of ``temperature_range``; those of the hooks of other indices differ
    #: (:class:`PmvSetpointHook`)
    _index_output = 'SET'
    _saturated_output = SET_SATURATED
    #: The prefixes of the EMS global variables of each zone with the setpoints of the index of the hook (heating,
    #: cooling), which it reports in each timestep (:data:`SET_SETPOINT_OUTPUTS`, since 2026-12-23); None for the
    #: hooks that report none (:class:`PmvSetpointHook`)
    _setpoint_variables: Optional[Tuple[str, str]] = tuple(SET_SETPOINT_OUTPUTS.values())
    #: Whether the hook reports the inputs of the index of each zone as it used them (:data:`SET_INPUT_OUTPUTS`, since
    #: 2026-12-23): those of the SET, in the models of the hooks of the SET
    _reports_inputs = True
    #: The kind of the hook in the arguments that its model keeps (the argument ``kind`` of
    #: :mod:`accim.sim.ems.hook_arguments`): 1, the hook of the SET; 2, that of comfort standard 24
    #: (:class:`Sun2026SetpointHook`); 3, that of the ATHB (:class:`AthbSetpointHook`); 4, that of the PMV
    #: (:class:`PmvSetpointHook`); None, for a hook whose arguments the models do not keep (none of accim)
    kept_kind: Optional[int] = 1
    #: The hook, for the messages about the People objects whose inputs it reads
    _hook_name = 'the hook of the SET'

    def __init__(self, zones: Sequence[str], set_cooling_setpoint: float, set_heating_setpoint: float,
                 met: Optional[float] = None, clo: Optional[float] = None, air_speed: Optional[float] = None,
                 position: Optional[str] = None, tolerance_k: float = 0.1, max_iterations: int = 20,
                 temperature_range: Optional[Tuple[float, float]] = None, method: str = 'table',
                 tr_mode: str = 'equal_air', clothing_sources: Optional[Dict[str, str]] = None,
                 air_speed_heating: Optional[float] = None):
        self.zones = [str(zone) for zone in zones]
        if not self.zones:
            raise ValueError('zones must name at least one zone.')
        self.set_cooling_setpoint = _check_number('set_cooling_setpoint', set_cooling_setpoint)
        self.set_heating_setpoint = _check_number('set_heating_setpoint', set_heating_setpoint)
        if not self.set_heating_setpoint < self.set_cooling_setpoint:
            raise ValueError(f'set_heating_setpoint ({set_heating_setpoint}) must be lower than set_cooling_setpoint '
                             f'({set_cooling_setpoint}).')
        if method not in SET_METHODS:
            raise ValueError(f'method must be one of {list(SET_METHODS)}, not {method!r}.')
        if tr_mode not in TR_MODES:
            raise ValueError(f'tr_mode must be one of {list(TR_MODES)}, not {tr_mode!r}.')
        from_people = [name for name, value in (('met', met), ('clo', clo), ('air_speed', air_speed)) if value is None]
        if method == 'table' and (from_people or tr_mode != 'equal_air'):
            raise ValueError(f"method='table' needs met, clo and air_speed (not {from_people}) and "
                             f"tr_mode='equal_air', with which the setpoints depend on the relative humidity only: use "
                             f"method='bisection' for the inputs of the People objects or the mean radiant "
                             f"temperature of the zones.")
        self.met = None if met is None else _check_number('met', met, 0.0)
        self.clo = None if clo is None else _check_number('clo', clo, 0.0)
        self.air_speed = None if air_speed is None else _check_number('air_speed', air_speed, 0.0)
        self.air_speed_heating = (None if air_speed_heating is None
                                  else _check_number('air_speed_heating', air_speed_heating, 0.0))
        for name, value, (low, high) in (('met', self.met, (1.0, 4.0)), ('clo', self.clo, (0.0, 1.5)),
                                         ('air_speed', self.air_speed, (0.0, 2.0)),
                                         ('air_speed_heating', self.air_speed_heating, (0.0, 2.0))):
            if value is not None and not low <= value <= high:
                warnings.warn(f'{name} = {value} is out of the range of the SET of pythermalcomfort ({low} to {high}).',
                              UserWarning, stacklevel=2)
        if position not in ('standing', 'sitting', None):
            raise ValueError(f"position must be 'standing', 'sitting' or None, not {position!r}.")
        # The posture as it was given, which the model keeps (kept_arguments): with None, a hook made again from the
        # model after its metabolic rate was changed has the posture of the new metabolic rate
        self._given_position = position
        if position is None and self.met is not None:
            position = 'sitting' if self.met <= 1.2 else 'standing'
        self.position = position
        self.tolerance_k = _check_number('tolerance_k', tolerance_k, 0.0)
        if self.tolerance_k <= 0:
            raise ValueError('tolerance_k must be greater than 0.')
        if isinstance(max_iterations, bool) or not isinstance(max_iterations, int) or max_iterations < 1:
            raise ValueError(f'max_iterations must be a positive integer, not {max_iterations!r}.')
        self.max_iterations = max_iterations
        temperature_range = SET_TEMPERATURE_RANGE if temperature_range is None else temperature_range
        low, high = (_check_number('temperature_range', value) for value in temperature_range)
        if not low < high:
            raise ValueError(f'temperature_range must be (lower, higher), not {temperature_range!r}.')
        self.temperature_range = (low, high)
        self.method = method
        self.tr_mode = tr_mode
        self.clothing_sources: Dict[str, str] = dict(clothing_sources or {})
        unknown = {zone: source for zone, source in self.clothing_sources.items()
                   if source not in _CLOTHING_SOURCES.values()}
        if unknown:
            raise ValueError(f'The clothing sources must be one of {sorted(set(_CLOTHING_SOURCES.values()))}, not '
                             f'{unknown}.')
        self.setpoints: Dict[str, Tuple[float, float]] = {}
        self.keys: Dict[str, str] = {}
        self.people: Dict[str, dict] = {}
        self.saturated_hours: Dict[str, float] = {}
        # The setpoints of each relative humidity of the table, calculated now (out of the callbacks of EnergyPlus)
        self.table = ([self.operative_temperatures(humidity) for humidity in _SET_HUMIDITIES]
                      if method == 'table' else None)

    def __repr__(self) -> str:
        return (f'SetSetpointHook(zones={self.zones!r}, set_cooling_setpoint={self.set_cooling_setpoint}, '
                f'set_heating_setpoint={self.set_heating_setpoint}, met={self.met}, clo={self.clo}, '
                f'air_speed={self.air_speed}, position={self.position!r}, method={self.method!r}, '
                f'tr_mode={self.tr_mode!r}, air_speed_heating={self.air_speed_heating})')

    def kept_arguments(self) -> Dict[str, Any]:
        """The arguments of the hook as its model keeps them (:mod:`accim.sim.ems.hook_arguments`, since accim 1.2.0),
        from which :meth:`from_model` makes the hook again: numbers by their names, with ``kind`` (:attr:`kept_kind`),
        ``method``, ``tr_mode`` and ``position`` by their numbers (:data:`_KEPT_CODES`) and ``temperature_range`` as
        ``temperature_low`` and ``temperature_high``. Those that are None are not kept: the inputs that the hook reads
        from the People objects, ``air_speed_heating``, and the posture that was not given (that of the metabolic rate,
        again). The zones, their keys and the schedules of their People objects are not arguments: the model has
        them.

        :raises ValueError: If the models do not keep the arguments of the hook (a class whose :attr:`kept_kind` is
            None).
        """
        if self.kept_kind is None:
            raise ValueError(f'The models do not keep the arguments of {type(self).__name__}.')
        return {
            'kind': self.kept_kind,
            'set_cooling_setpoint': self.set_cooling_setpoint,
            'set_heating_setpoint': self.set_heating_setpoint,
            'met': self.met,
            'clo': self.clo,
            'air_speed': self.air_speed,
            'air_speed_heating': self.air_speed_heating,
            'position': _KEPT_CODES['position'].get(getattr(self, '_given_position', self.position)),
            'tolerance_k': self.tolerance_k,
            'max_iterations': self.max_iterations,
            'temperature_low': self.temperature_range[0],
            'temperature_high': self.temperature_range[1],
            'method': _KEPT_CODES['method'][self.method],
            'tr_mode': _KEPT_CODES['tr_mode'][self.tr_mode],
        }

    @classmethod
    def _kept_to_arguments(cls, values: Mapping[str, Any]) -> Dict[str, Any]:
        """The arguments of the class that a model keeps (:meth:`kept_arguments`), as the class takes them; without the
        zones and what the model gives (:meth:`from_model`)."""
        arguments = _kept_common_arguments(values)
        arguments.update(set_cooling_setpoint=_kept_value(values, 'set_cooling_setpoint'),
                         set_heating_setpoint=_kept_value(values, 'set_heating_setpoint'),
                         method=_kept_choice(values, 'method'))
        return arguments

    @classmethod
    def _model_arguments(cls, building, zones: Sequence[str]) -> Dict[str, Any]:
        """The arguments of the class that :meth:`from_model` reads from other objects of the model: none (the hook of
        comfort standard 24 reads the minimum heating setpoints of its zones)."""
        return {}

    @classmethod
    def from_model(cls, building) -> 'SetSetpointHook':
        """Make again the hook of a model prepared by :func:`apply_set_setpoints` or
        :func:`apply_sun2026_setpoints` (accim 1.2.0 or later), from the arguments that the model keeps
        (:mod:`accim.sim.ems.hook_arguments`, as :func:`modify_set_setpoints` may have changed them) and its zones (those
        with the sensor ``SET_RH_<zone>``, with their keys and the schedules of their People objects): the hook that the
        function that prepared the model returned, for the simulations of the model in another process or another day
        (``run_ep(backend='api')`` makes it so for each model of a folder). It does not change the model.

        ``SetSetpointHook.from_model`` makes the hook of the kind that the model keeps: a :class:`Sun2026SetpointHook`
        for comfort standard 24, and a :class:`PmvSetpointHook` (a hook by bisection of this class, with the PMV
        instead of the SET) for the models of :func:`apply_pmv_hook_setpoints`; ``Sun2026SetpointHook.from_model`` and
        ``PmvSetpointHook.from_model`` take their own models only. With ``method='table'``, the table of the setpoints
        is calculated again (pythermalcomfort).

        :param building: The model (eppy).
        :return: The hook.
        :raises ValueError: If the model keeps no arguments, keeps those of another hook, has not the zones of the hook
            or the People objects whose inputs it reads, or the arguments are not valid (for instance, a heating
            setpoint of the SET that is not lower than the cooling one).
        """
        kind, values = _kept_hook_class(building, cls)
        keys = _kept_zones(building)
        arguments = kind._kept_to_arguments(values)
        needed = [name for name in ('met', 'clo', 'air_speed') if arguments.get(name) is None]
        people = _people_inputs(building, list(keys), needed, hook=kind._hook_name) if needed else {}
        hook = kind(list(keys), clothing_sources={zone: item['clothing_source'] for zone, item in people.items()},
                    **arguments, **kind._model_arguments(building, list(keys)))
        hook.keys = dict(keys)
        hook.people = {zone: dict(item, key=keys[zone]) for zone, item in people.items()}
        return hook

    def _index(self, air_temperature, mean_radiant_temperature, air_speed, relative_humidity, met, clo, position):
        """The index whose setpoints the bisection inverts, which grows with the temperature: the SET
        (:func:`standard_effective_temperature`); the hooks of other indices override it
        (:class:`PmvSetpointHook`)."""
        return standard_effective_temperature(air_temperature, mean_radiant_temperature, air_speed, relative_humidity,
                                              met, clo, position)

    def posture(self, met: float) -> str:
        """The posture of the SET with a metabolic rate (met): that of the hook, or, if it has none (with the metabolic
        rate of the People objects), 'sitting' with 1.2 met or less and 'standing' above it."""
        if self.position is not None:
            return self.position
        return 'sitting' if met <= 1.2 else 'standing'

    def _inputs(self, met: Optional[float], clo: Optional[float],
                air_speed: Optional[float]) -> Tuple[float, float, float]:
        """The metabolic rate, clothing insulation and air speed given, or those of the hook."""
        values = []
        for name, given in (('met', met), ('clo', clo), ('air_speed', air_speed)):
            value = getattr(self, name) if given is None else given
            if value is None:
                raise ValueError(f'The hook reads {name} from the People objects in each timestep: give it.')
            values.append(float(value))
        return values[0], values[1], values[2]

    def prepare(self) -> None:
        """Calculate the SET with numbers and with arrays of two values (the calls of the bisection, also with the mean
        radiant temperature of the zone), which :func:`accim.sim.energyplus_api.run_simulation` does in the process of
        the simulation before it loads the library of the API of EnergyPlus, so that the first calls of ``set_tmp``
        (and the compilation of numba) are made before it (see the class); the first SET of a process also chooses the
        function with which it calculates the others (:func:`standard_effective_temperature`). The inputs that the
        hook reads from the
        People objects are 1.1 met, 0.5 clo and 0.1 m/s in these calls (numba compiles the functions for the types of
        their arguments, not for their values). With ``method='table'``, it calculates the SET with numbers only,
        that of the SET of each zone, which the hook reports with either method (since 2026-12-23; nothing, before:
        the table is calculated when the hook is made, which can be in another process: a hook given as an object to
        a simulation in another process, ``run_ep(backend='api', hooks=[hook])``, imports pythermalcomfort there
        since then, some 2 s; the hook made from the arguments that the model keeps did already). It also resets
        :attr:`saturated_hours`.
        """
        self.saturated_hours = {}
        met = 1.1 if self.met is None else self.met
        clo = 0.5 if self.clo is None else self.clo
        air_speed = 0.1 if self.air_speed is None else self.air_speed
        position = self.posture(met)
        # The SET of each zone (zone_set), with either method; with air_speed_heating, also with numbers
        standard_effective_temperature(25.0, 25.0, air_speed, 50.0, met, clo, position)
        if self.method != 'bisection':
            return
        import numpy as np

        temperatures = np.array([24.0, 26.0])
        standard_effective_temperature(temperatures, temperatures, air_speed, 50.0, met, clo, position)
        standard_effective_temperature(temperatures, 25.0, air_speed, 50.0, met, clo, position)
        if self.air_speed_heating is not None:
            # The bisection with the air speed of each setpoint
            speeds = np.array([self.heating_air_speed(air_speed), air_speed])
            standard_effective_temperature(temperatures, temperatures, speeds, 50.0, met, clo, position)
            standard_effective_temperature(temperatures, 25.0, speeds, 50.0, met, clo, position)

    def heating_air_speed(self, air_speed):
        """The air speed of the heating setpoint (m/s) with an air speed of the hook or of a People object (a number,
        or an array): itself, or, with ``air_speed_heating``, the lower of both (see the class)."""
        if self.air_speed_heating is None:
            return air_speed
        import numpy as np

        slower = np.minimum(self.air_speed_heating, air_speed)
        return float(slower) if np.ndim(slower) == 0 else slower

    def setpoints_of_humidity(self, relative_humidity: float) -> Tuple[float, float]:
        """The setpoints of a relative humidity (%): with ``method='table'``, interpolated linearly in the table of the
        hook (from 0 to 100 %, every 1 %; the humidities out of it take those of its ends); with ``'bisection'``, those
        of :meth:`operative_temperatures`.

        :return: (heating, cooling).
        """
        import numpy as np

        if self.table is None:
            return self.operative_temperatures(relative_humidity)
        humidity = min(max(float(relative_humidity), _SET_HUMIDITIES[0]), _SET_HUMIDITIES[-1])
        return (float(np.interp(humidity, _SET_HUMIDITIES, [row[0] for row in self.table])),
                float(np.interp(humidity, _SET_HUMIDITIES, [row[1] for row in self.table])))

    def inverted_temperatures(self, relative_humidity: float, mean_radiant_temperature: Optional[float] = None,
                              met: Optional[float] = None, clo: Optional[float] = None,
                              air_speed: Optional[float] = None) -> Tuple[float, float]:
        """The temperatures (°C) whose SET is the heating and the cooling setpoints of the SET, found by bisection (both
        at once) within a range (its limits, if the SET of the setpoint is out of it): with ``tr_mode='equal_air'``,
        the operative temperatures (the air and mean radiant temperatures equal to them), within ``temperature_range``;
        with ``'zone'``, the air temperatures with the mean radiant temperature given, within those whose operative
        temperatures, (air + mean radiant temperature)/2, are within ``temperature_range``: from 2·low − MRT to
        2·high − MRT (the decision of the author of 2026-11-18 in ``notes/decisions.md``; before, from low to high).

        :param relative_humidity: The relative humidity of the zone (%).
        :param mean_radiant_temperature: The mean radiant temperature of the zone (°C), with ``tr_mode='zone'``.
        :param met: The metabolic rate (met), instead of that of the hook (which it needs if the hook has none); and so
            ``clo`` (clo) and ``air_speed`` (m/s).
        :return: (heating, cooling).
        :raises ValueError: With ``tr_mode='zone'`` and no mean radiant temperature, or without an input that the hook
            reads from the People objects.
        """
        import numpy as np

        met, clo, air_speed = self._inputs(met, clo, air_speed)
        position = self.posture(met)
        # The air speed of each setpoint: with air_speed_heating, that of the heating setpoint is not that of the fans
        still = self.heating_air_speed(air_speed)
        speeds = air_speed if still == air_speed else np.array([still, air_speed])
        if self.tr_mode == 'zone':
            if mean_radiant_temperature is None:
                raise ValueError("With tr_mode='zone', the mean radiant temperature of the zone is needed.")
            radiant = float(mean_radiant_temperature)

            def standard(temperatures):
                return np.asarray(self._index(temperatures, radiant, speeds, relative_humidity, met, clo, position),
                                  dtype=float).reshape(2)
        else:
            def standard(temperatures):
                return np.asarray(self._index(temperatures, temperatures, speeds, relative_humidity, met, clo,
                                              position), dtype=float).reshape(2)

        return _bisect(standard, (self.set_heating_setpoint, self.set_cooling_setpoint),
                       self._bisection_range(mean_radiant_temperature), self.tolerance_k, self.max_iterations)

    def _bisection_range(self, mean_radiant_temperature: Optional[float]) -> Tuple[float, float]:
        """The range of the temperatures of the bisection of :meth:`inverted_temperatures` (°C): ``temperature_range``,
        or, with ``tr_mode='zone'``, that of the air temperatures whose operative temperatures with the mean radiant
        temperature of the zone are within it, 2·low − MRT to 2·high − MRT."""
        low, high = self.temperature_range
        if self.tr_mode != 'zone':
            return low, high
        radiant = float(mean_radiant_temperature)
        return 2 * low - radiant, 2 * high - radiant

    def operative_temperatures(self, relative_humidity: float, mean_radiant_temperature: Optional[float] = None,
                               met: Optional[float] = None, clo: Optional[float] = None,
                               air_speed: Optional[float] = None) -> Tuple[float, float]:
        """The setpoints of the operative temperature (°C) that the hook gives to the ACCIS, within
        ``temperature_range``: the temperatures of :meth:`inverted_temperatures`, with ``tr_mode='equal_air'``, or,
        with ``'zone'``, the operative temperatures of its air temperatures with the mean radiant temperature of the
        zone, (air + mean radiant temperature)/2 (the operative temperature of the thermostats of the ACCIS, the output
        Zone Operative Temperature of EnergyPlus), which are the limits of ``temperature_range`` themselves when the
        air temperatures are at the limits of their range. The arguments are those of :meth:`inverted_temperatures`.

        :return: (heating, cooling).
        """
        return self._operative(self.inverted_temperatures(relative_humidity, mean_radiant_temperature, met, clo,
                                                          air_speed), mean_radiant_temperature)

    def _operative(self, temperatures: Tuple[float, float],
                   mean_radiant_temperature: Optional[float]) -> Tuple[float, float]:
        """The setpoints of the operative temperature of the temperatures of :meth:`inverted_temperatures` (see
        :meth:`operative_temperatures`)."""
        heating, cooling = temperatures
        if self.tr_mode != 'zone':
            return heating, cooling
        radiant = float(mean_radiant_temperature)
        # The air temperatures at a limit of the range of the bisection give the limit of temperature_range itself:
        # (2·low − MRT + MRT)/2 can be a rounding error away from it, and saturated() compares them exactly
        limits = dict(zip(self._bisection_range(radiant), self.temperature_range))
        return tuple(limits.get(value, (value + radiant) / 2) for value in (heating, cooling))

    def saturated(self, heating: float, cooling: float) -> bool:
        """True if a setpoint of the operative temperature that the hook gives to the ACCIS
        (:meth:`operative_temperatures`; with ``method='table'``, a setpoint of the table) is at a limit of
        ``temperature_range``: the bisection gives the limit itself when the SET of the setpoint is out of the range
        (with ``tr_mode='zone'``, when the air temperature is at a limit of its range, whose setpoint is the limit of
        ``temperature_range``)."""
        return heating in self.temperature_range or cooling in self.temperature_range

    def finish(self) -> None:
        """Warn of the hours in which a setpoint was at a limit of ``temperature_range``, if any, after a simulation
        (:func:`accim.sim.energyplus_api.run_simulation` calls it)."""
        hours = {zone: value for zone, value in self.saturated_hours.items() if value > 0}
        if hours:
            warnings.warn(f'The setpoints of the SET were at a limit of temperature_range {self.temperature_range} °C '
                          f'(the SET of the setpoint is out of it) in '
                          + ', '.join(f'{zone}: {value:.2f} h' for zone, value in hours.items())
                          + ' (the outputs SETsaturated_<zone>): widen temperature_range, or check the setpoints of '
                            'the SET, the inputs of the occupants and the mean radiant temperature of the zones.',
                          UserWarning, stacklevel=2)

    def _saturation(self, controller, zone: str, saturated: bool) -> None:
        """Report whether a setpoint of a zone is at a limit of ``temperature_range`` in a timestep: the output
        ``SETsaturated_<zone>`` is the length of the timestep (``ZoneTimeStep``, h) or 0, and the hours out of the
        warm-up days of the run periods are added to :attr:`saturated_hours`."""
        step = controller.get('ZoneTimeStep') or 0.0
        controller.set(f'{self._saturated_output}_{zone}', step if saturated else 0.0)
        if saturated and _in_run_period(controller):
            self.saturated_hours[zone] = self.saturated_hours.get(zone, 0.0) + step

    def _not_given(self, controller, zone: str) -> None:
        """A timestep in which the hook gives no setpoints to a zone (without the values of its sensors): no hours at a
        limit (the output is summed), the flag of the zone at -1, and :meth:`_skipped`. The flag tells the EMS that a
        hook ran and gave no setpoints: the program ApplyHookSetpoints_<zone> keeps those of the ACCIS (and sets the
        flag back to 0), and the fallback of the EMS of the setpoints of the SET does nothing, so that the model with
        it gives the results of the model without it (:mod:`accim.sim.ems.set_feedback`; the review of 2026-11-18)."""
        controller.set(f'{self._saturated_output}_{zone}', 0.0)
        _give_no_setpoints(controller, zone)
        self._skipped(controller, zone)

    def zone_set(self, air_temperature, mean_radiant_temperature, relative_humidity, met: Optional[float] = None,
                 clo: Optional[float] = None, air_speed: Optional[float] = None):
        """The SET of a zone (°C) with the metabolic rate, clothing insulation, air speed and posture of the hook, or
        those given (:func:`standard_effective_temperature`); numbers, or arrays of the temperatures and humidity.
        With ``air_speed_heating``, it is that of the occupants who have the air speed of their fans only when they
        need it (:func:`_occupant_set`, see the class)."""
        met, clo, air_speed = self._inputs(met, clo, air_speed)
        return _occupant_set(self, air_temperature, mean_radiant_temperature, air_speed, relative_humidity, met, clo,
                             self.posture(met))

    def _set_with_its_inputs(self, controller, zone: str, air: float, radiant: float, humidity: float,
                             met: Optional[float], clo: Optional[float], air_speed: Optional[float]) -> float:
        """The SET of a zone in a timestep (:meth:`zone_set`), once the hook has reported the inputs with which it
        calculates it (:data:`SET_INPUT_OUTPUTS`, since 2026-12-23), in the order of the arguments of
        :func:`standard_effective_temperature`: the mean air temperature and the mean radiant temperature that its
        sensors read, the air speed (with ``air_speed_heating``, that of the two with which this SET is calculated),
        the relative humidity that its sensor read, the metabolic rate and the clothing insulation of its occupants,
        and their posture, as a number (1, 'sitting'; 2, 'standing'). That function of them is this SET. They are set
        here only, with the SET: in the timesteps without the SET of the zone, the seven keep their values, as it
        does."""
        met, clo, air_speed = self._inputs(met, clo, air_speed)
        position = self.posture(met)
        value, speed = _occupant_set_and_air_speed(self, air, radiant, air_speed, humidity, met, clo, position)
        numbers = (air, radiant, speed, humidity, met, clo, _KEPT_CODES['position'][position])
        for (prefix, _), number in zip(SET_INPUT_OUTPUTS.values(), numbers):
            controller.set(f'{prefix}_{zone}', number)
        return value

    def _clothing(self, controller, zone: str) -> Optional[float]:
        """The clothing insulation of the People object of a zone in a timestep (see the class), or None if its sensor
        has no value yet (the clothing insulation of the dynamic model is 0 until EnergyPlus calculates it)."""
        source = self.clothing_sources.get(zone, 'schedule')
        if source == 'method':
            source = 'dynamic' if controller.get(f"{_PEOPLE_SENSORS['clothing_method']}_{zone}") == 2 else 'schedule'
        if source == 'dynamic':
            value = controller.get(f"{_PEOPLE_SENSORS['clothing_value']}_{zone}")
            return value if value is not None and value > 0 else None
        value = controller.get(f"{_PEOPLE_SENSORS['clothing']}_{zone}")
        return value if value is not None and value >= 0 else None

    def zone_inputs(self, controller, zone: str) -> Optional[Tuple[Optional[float], float, float, float]]:
        """The inputs of the SET of a zone in a timestep: (mean radiant temperature of the zone, or None; metabolic
        rate; clothing insulation; air speed), those of the hook or those of the People object of the zone (see the
        class); None if a sensor has no value yet."""
        radiant = controller.get(f'SET_MRT_{zone}')
        if self.tr_mode == 'zone' and radiant is None:
            return None
        met, clo, air_speed = self.met, self.clo, self.air_speed
        if met is None:
            activity = controller.get(f"{_PEOPLE_SENSORS['activity']}_{zone}")
            if activity is None or activity <= 0:
                return None
            met = activity / MET_ACTIVITY_LEVEL
        if clo is None:
            clo = self._clothing(controller, zone)
            if clo is None:
                return None
        if air_speed is None:
            air_speed = controller.get(f"{_PEOPLE_SENSORS['air_speed']}_{zone}")
            if air_speed is None or air_speed < 0:
                return None
        return radiant, met, clo, air_speed

    def _given(self, controller, zone: str, heating: float, cooling: float) -> None:
        """Called when the hook has given the setpoints of a zone (for the subclasses)."""

    def _report(self, controller, zone: str, value: float) -> None:
        """Called with the SET of a zone, once the hook has set ``SET_<zone>`` (for the subclasses)."""

    def _skipped(self, controller, zone: str) -> None:
        """Called when the hook does not calculate the SET of a zone in a timestep: without the values of its sensors,
        or with an activity level or a clothing insulation of the dynamic model of 0 (for the subclasses)."""

    def __call__(self, controller, calling_point: str) -> None:
        if calling_point != _CALLING_POINT:
            return
        _check_before_programs(self, controller)
        for zone in self.zones:
            if self._setpoint_variables is not None:
                # The setpoints of the SET of the hook, in every timestep in which it runs (also in those in which it
                # gives no setpoints of the operative temperature: they are averaged outputs, and numbers of the hook)
                for prefix, value in zip(self._setpoint_variables,
                                         (self.set_heating_setpoint, self.set_cooling_setpoint)):
                    controller.set(f'{prefix}_{zone}', value)
            humidity = controller.get(f'SET_RH_{zone}')
            # The relative humidity that the hook read, with which verify_accim_simulation calculates its setpoints
            # again (0: none)
            controller.set(f'{HUMIDITY_PREFIX}{zone}', 0.0 if humidity is None else humidity)
            if humidity is None:
                self._not_given(controller, zone)
                continue
            inputs = self.zone_inputs(controller, zone)
            if inputs is None:
                self._not_given(controller, zone)
                continue
            radiant, met, clo, air_speed = inputs
            if self.table is not None:
                heating, cooling = self.setpoints_of_humidity(humidity)
            else:
                heating, cooling = self.operative_temperatures(humidity, radiant, met, clo, air_speed)
            self.setpoints[zone] = (heating, cooling)
            _give_setpoints(controller, zone, heating, cooling)
            self._saturation(controller, zone, self.saturated(heating, cooling))
            self._given(controller, zone, heating, cooling)
            # The index of the zone (its SET), with either method since 2026-12-23: one SET of numbers for each zone
            # and timestep, with the values of its sensors
            air = controller.get(f'SET_MAT_{zone}')
            if air is not None and radiant is not None:
                if self._reports_inputs:
                    value = self._set_with_its_inputs(controller, zone, air, radiant, humidity, met, clo, air_speed)
                else:
                    value = self.zone_set(air, radiant, humidity, met, clo, air_speed)
                controller.set(f'{self._index_output}_{zone}', value)
                self._report(controller, zone, value)
            else:
                self._skipped(controller, zone)


def causal_tsv(set_value):
    """The thermal sensation vote of the causal SET model of Sun, Brager & Schiavon (2026), Energy and Buildings 370,
    118097, Fig. 7a: TSV = 0.11·SET − 2.6 (:data:`SUN2026_TSV_SLOPE`, :data:`SUN2026_TSV_INTERCEPT`).

    :param set_value: The SET (°C), a number or an array.
    :return: The TSV (a number, or an array).
    """
    return SUN2026_TSV_SLOPE * set_value + SUN2026_TSV_INTERCEPT


def _sun2026_comfort_mode(comfort_mode: Any) -> int:
    """The number of a comfort mode of comfort standard 24 (:data:`SUN2026_COMFORT_MODES`), given by its number or by
    its name."""
    if isinstance(comfort_mode, str):
        names = {name.upper(): number for number, name in SUN2026_COMFORT_MODES.items()}
        number = names.get(comfort_mode.strip().upper().replace('±', '+/-'))
        if number is not None:
            return number
    elif not isinstance(comfort_mode, bool) and comfort_mode in SUN2026_COMFORT_MODES:
        return int(comfort_mode)
    choices = [f'{number} ({name!r})' for number, name in SUN2026_COMFORT_MODES.items()]
    raise ValueError(f'comfort_mode must be one of {", ".join(choices)}, not {comfort_mode!r}.')


def _sun2026_tsv_limit(tsv_limit: Optional[float], category: Optional[int], warn: bool = True) -> float:
    """The half-width of the band of TSV of comfort standard 24: that of the category (80 and 90 give the published
    one, :data:`SUN2026_TSV_LIMIT`) or ``tsv_limit``, which can also be an extrapolated one (with a warning)."""
    if category is not None and (isinstance(category, bool) or category not in (80, 90)):
        raise ValueError(f'category must be 80 or 90 (both give the band of TSV ±{SUN2026_TSV_LIMIT}), not '
                         f'{category!r}.')
    if tsv_limit is None:
        return SUN2026_TSV_LIMIT
    value = _check_number('tsv_limit', tsv_limit)
    if value == SUN2026_TSV_LIMIT:
        return value
    if value not in SUN2026_EXTRAPOLATED_TSV_LIMITS:
        raise ValueError(f'tsv_limit must be {SUN2026_TSV_LIMIT} (the band of Sun, Brager & Schiavon, 2026) or one of '
                         f'{list(SUN2026_EXTRAPOLATED_TSV_LIMITS)} (extrapolated), not {tsv_limit!r}.')
    if warn:
        band = [round((sign * value - SUN2026_TSV_INTERCEPT) / SUN2026_TSV_SLOPE, 2) for sign in (-1, 1)]
        warnings.warn(f'tsv_limit = {value} is a linear extrapolation of the causal SET model of Sun, Brager & '
                      f'Schiavon (2026), which publishes the band of TSV ±{SUN2026_TSV_LIMIT} only: SET = '
                      f'(±tsv_limit + 2.6)/0.11 gives the band {band[0]} to {band[1]} °C of SET.', UserWarning,
                      stacklevel=3)
    return value


def sun2026_set_setpoints(comfort_mode: Any = 1, tsv_limit: Optional[float] = None,
                          set_offset: Optional[float] = None, category: Optional[int] = None) -> Tuple[float, float]:
    """The heating and cooling setpoints of the SET (°C) of comfort standard 24, INT Sun2026 SET (the causal SET model
    of Sun, Brager & Schiavon, 2026, Energy and Buildings 370, 118097, Fig. 7a: TSV = 0.11·SET − 2.6; decisions of the
    author of 2026-11-10, ``notes/PROPUESTA_ADAPTACION_INTERIOR_v03.md``, section 6):

    - comfort mode 1, 'SET band': the SET of the limits of the band of TSV ±tsv_limit, SET = (∓tsv_limit + 2.6)/0.11
      (19.09 and 28.18 °C with 0.5, which the paper rounds to 19 and 28 °C);
    - comfort mode 2, 'SET neutral +/- offset': the neutral SET of the paper, 23.6 °C, ∓ ``set_offset`` (K of SET).

    :param comfort_mode: 1 or 'SET band' (the default), or 2 or 'SET neutral +/- offset'.
    :param tsv_limit: The half-width of the band of TSV: None for that of the paper (0.5, also that of the categories
        80 and 90); 0.7 and 1.0 are a linear extrapolation of the model, with a warning.
    :param set_offset: With comfort mode 2, and only with it, the offset of the setpoints from the neutral SET (K, a
        positive number).
    :param category: 80 or 90 (both give the band of TSV ±0.5), or None.
    :return: (heating, cooling).
    :raises ValueError: If an argument is not valid.
    """
    mode = _sun2026_comfort_mode(comfort_mode)
    limit = _sun2026_tsv_limit(tsv_limit, category)
    if mode == 1:
        if set_offset is not None:
            raise ValueError("set_offset is only used with comfort mode 2 ('SET neutral +/- offset').")
        return ((-limit - SUN2026_TSV_INTERCEPT) / SUN2026_TSV_SLOPE,
                (limit - SUN2026_TSV_INTERCEPT) / SUN2026_TSV_SLOPE)
    if set_offset is None:
        raise ValueError("Comfort mode 2 ('SET neutral +/- offset') needs set_offset, the offset of the setpoints from "
                         f'the neutral SET of {SUN2026_NEUTRAL_SET} °C (K).')
    offset = _check_number('set_offset', set_offset)
    if offset <= 0:
        raise ValueError(f'set_offset must be greater than 0, not {set_offset!r}.')
    return SUN2026_NEUTRAL_SET - offset, SUN2026_NEUTRAL_SET + offset


class Sun2026SetpointHook(SetSetpointHook):
    """The hook of comfort standard 24, INT Sun2026 SET (the causal SET model of Sun, Brager & Schiavon, 2026; task F1
    of block F): a hook of the SET by bisection (:class:`SetSetpointHook` with ``method='bisection'``) whose setpoints
    of the SET are those of its comfort mode (:func:`sun2026_set_setpoints`), with the inputs of the People objects of
    the zones and, by default, the mean radiant temperature of each zone (``tr_mode='zone'``, decision 4 of the author
    of 2026-11-10); :func:`apply_sun2026_setpoints` prepares the model and returns it.

    Besides the SET of each zone (``SET_<zone>``) and the setpoints of the SET of its comfort mode (``SET Heating
    Setpoint_<zone>`` and ``SET Cooling Setpoint_<zone>``, as :class:`SetSetpointHook`: the limits of the band of TSV
    in comfort mode 1), it sets in each timestep the causal TSV of the zone
    (``TSV_causal_<zone>``, :func:`causal_tsv` of its SET) and its occupied hours with the SET within the band of TSV
    ±tsv_limit (``HoursInCausalBand_<zone>``: the length of the timestep in hours, ZoneTimeStep, if the zone is
    occupied, the sensor ``Occ_count_<zone>`` of the ACCIS, and its SET is within the band, and 0 otherwise; as the hour
    counters of the ACCIS, the SET is that of the conditions of the previous timestep and the occupants those of the
    timestep), which EnergyPlus reports (the band is that of ``tsv_limit`` in both comfort modes). The minimum and
    maximum of the setpoints of B5 (``heating_setpoint_minimum`` and ``cooling_setpoint_maximum``) bound its setpoints
    in the EMS after it, as those of any hook (decision 3 of the author: no own minimum): in each zone without a
    minimum heating setpoint (``heating_minimums``) whose heating setpoint falls below
    :data:`SET_HEATING_WARNING_TEMPERATURE`, it warns once (in the process of the simulation), and keeps the first such
    setpoint in :attr:`low_heating_setpoints`.

    In the parametric module, the reducers and the reader ``SetComfort`` of
    :mod:`accim.parametric_and_optimisation.objectives` make objectives and constraints of the optimisations of these
    outputs and of the hours with a setpoint at a limit (since 2026-12-12).

    :param zones: The zones, by their names in the EMS objects.
    :param comfort_mode: 1 or 'SET band' (the default), or 2 or 'SET neutral +/- offset'
        (:data:`SUN2026_COMFORT_MODES`).
    :param category: 80 (the default) or 90: both give the band of TSV ±0.5.
    :param tsv_limit: The half-width of the band of TSV (None for 0.5; 0.7 and 1.0 with a warning).
    :param set_offset: With comfort mode 2, the offset of the setpoints from the neutral SET (K).
    :param tr_mode: 'zone' (the default) or 'equal_air' (:data:`TR_MODES`).
    :param heating_minimums: The minimum heating setpoint of each zone (°C, ``{zone: None}`` without it), which
        :func:`apply_sun2026_setpoints` reads from the model.
    :param met: ``met``, ``clo``, ``air_speed``, ``position``, ``tolerance_k`` (0.05 K by default), ``max_iterations``,
        ``temperature_range``, ``clothing_sources`` and ``air_speed_heating``: those of :class:`SetSetpointHook` (the
        metabolic rate, the clothing insulation and the air speed are those of the People objects by default: decision
        5 of the author; with ``air_speed_heating``, the air speed of the People objects is that of the fans that the
        occupants control: the heating setpoint is that of ``air_speed_heating``, and the SET of the zone, its causal
        TSV and its hours within the band are those of the occupants who have their fans only when they need them).
    :ivar band: The SET of the limits of the band of TSV ±tsv_limit (°C).
    :ivar low_heating_setpoints: The first heating setpoint below :data:`SET_HEATING_WARNING_TEMPERATURE` of each zone
        without a minimum heating setpoint.
    """

    #: Its comfort standard (:mod:`accim.sim.standards`)
    comfort_standard = 24
    kept_kind = 2

    def __init__(self, zones: Sequence[str], comfort_mode: Any = 1, category: int = 80,
                 tsv_limit: Optional[float] = None, set_offset: Optional[float] = None, tr_mode: str = 'zone',
                 met: Optional[float] = None, clo: Optional[float] = None, air_speed: Optional[float] = None,
                 position: Optional[str] = None, tolerance_k: float = 0.05, max_iterations: int = 20,
                 temperature_range: Optional[Tuple[float, float]] = None,
                 heating_minimums: Optional[Dict[str, Optional[float]]] = None,
                 clothing_sources: Optional[Dict[str, str]] = None, air_speed_heating: Optional[float] = None):
        heating, cooling = sun2026_set_setpoints(comfort_mode, tsv_limit, set_offset, category)
        super().__init__(zones, cooling, heating, met=met, clo=clo, air_speed=air_speed, position=position,
                         tolerance_k=tolerance_k, max_iterations=max_iterations, temperature_range=temperature_range,
                         method='bisection', tr_mode=tr_mode, clothing_sources=clothing_sources,
                         air_speed_heating=air_speed_heating)
        self.comfort_mode = _sun2026_comfort_mode(comfort_mode)
        self.category = category
        self.tsv_limit = _sun2026_tsv_limit(tsv_limit, category, warn=False)
        self.set_offset = None if set_offset is None else float(set_offset)
        self.band = ((-self.tsv_limit - SUN2026_TSV_INTERCEPT) / SUN2026_TSV_SLOPE,
                     (self.tsv_limit - SUN2026_TSV_INTERCEPT) / SUN2026_TSV_SLOPE)
        minimums = dict(heating_minimums or {})
        self.heating_minimums: Dict[str, Optional[float]] = {zone: minimums.get(zone) for zone in self.zones}
        self.low_heating_setpoints: Dict[str, float] = {}

    def __repr__(self) -> str:
        return (f'Sun2026SetpointHook(zones={self.zones!r}, comfort_mode={self.comfort_mode}, '
                f'category={self.category!r}, tsv_limit={self.tsv_limit}, set_offset={self.set_offset}, '
                f'tr_mode={self.tr_mode!r}, air_speed_heating={self.air_speed_heating})')

    def kept_arguments(self) -> Dict[str, Any]:
        """The arguments of the hook as its model keeps them (see :meth:`SetSetpointHook.kept_arguments`): with its
        comfort mode (by its number), category, ``tsv_limit`` and ``set_offset`` instead of the setpoints of the SET
        (:func:`sun2026_set_setpoints` gives them) and of the method (the bisection)."""
        values = super().kept_arguments()
        for name in ('set_cooling_setpoint', 'set_heating_setpoint', 'method'):
            del values[name]
        values.update(comfort_mode=self.comfort_mode, category=self.category, tsv_limit=self.tsv_limit,
                      set_offset=self.set_offset)
        return values

    @classmethod
    def _kept_to_arguments(cls, values: Mapping[str, Any]) -> Dict[str, Any]:
        arguments = _kept_common_arguments(values)
        arguments.update(comfort_mode=_kept_value(values, 'comfort_mode'), category=values.get('category'),
                         tsv_limit=values.get('tsv_limit'), set_offset=values.get('set_offset'))
        return arguments

    @classmethod
    def _model_arguments(cls, building, zones: Sequence[str]) -> Dict[str, Any]:
        """The minimum heating setpoints of the zones of the model, as :func:`apply_sun2026_setpoints` reads them
        (those of the model now: :meth:`from_model` after ``heating_setpoint_minimum`` was changed gives the hook of
        the new ones)."""
        from accim.sim.ems.setpoint_limits import zone_limits

        limits = zone_limits(building)
        return {'heating_minimums': {zone: limits.get(zone, {}).get('AHSTmin') for zone in zones}}

    def _given(self, controller, zone: str, heating: float, cooling: float) -> None:
        if (heating >= SET_HEATING_WARNING_TEMPERATURE or self.heating_minimums.get(zone) is not None
                or zone in self.low_heating_setpoints):
            return
        self.low_heating_setpoints[zone] = heating
        warnings.warn(f'The heating setpoint of comfort standard 24 (INT Sun2026 SET) of the zone {zone} is '
                      f'{heating:.2f} °C, below {SET_HEATING_WARNING_TEMPERATURE} °C, and the zone has no minimum '
                      f'heating setpoint: give heating_setpoint_minimum (AddAccis, modify_accis or zone_arguments) '
                      f'before apply_sun2026_setpoints to bound it (the inverted heating setpoint falls below 18 °C '
                      f'from about 0.73 clo at 0.1 m/s).', UserWarning, stacklevel=2)

    def _report(self, controller, zone: str, value: float) -> None:
        controller.set(f'TSV_causal_{zone}', causal_tsv(value))
        occupants = controller.get(f'Occ_count_{zone}')
        step = controller.get('ZoneTimeStep')
        occupied = occupants is not None and occupants > 0 and step is not None
        controller.set(f'{_SUN2026_HOURS}_{zone}',
                       step if occupied and self.band[0] <= value <= self.band[1] else 0.0)

    def _skipped(self, controller, zone: str) -> None:
        # A timestep without the SET of the zone has no hours within the band (the output is summed: before finding A5
        # of the self-audit of 2026-11-11, it kept those of the last timestep with the SET); SET_<zone> and
        # TSV_causal_<zone>, averaged, keep their last values
        controller.set(f'{_SUN2026_HOURS}_{zone}', 0.0)


def _model_output_frequencies(building) -> List[str]:
    """The reporting frequencies of the Output:Variable objects of the EMS output variables of a model (those of the
    ACCIS, in an output IDF of :class:`accim.sim.accis.AddAccis`), in their order; ``['Hourly']`` if it has none."""
    ems_outputs = {str(o.Name).strip().upper() for o in building.idfobjects['EnergyManagementSystem:OutputVariable']}
    frequencies: List[str] = []
    for output in building.idfobjects['Output:Variable']:
        if str(output.Variable_Name).strip().upper() in ems_outputs:
            frequency = str(output.Reporting_Frequency).strip().capitalize()
            if frequency and frequency not in frequencies:
                frequencies.append(frequency)
    return frequencies or ['Hourly']


def _add_zone_output_variables(building, keys: Dict[str, str], variables: Sequence[str],
                               frequencies: Sequence[str]) -> None:
    """Request some output variables of EnergyPlus of each zone (Output:Variable objects with the key of the zone), at
    the frequencies given, unless the model requests them already (with the key of the zone or '*')."""
    requested = {(str(o.Key_Value).strip().upper(), str(o.Variable_Name).strip().upper(),
                  str(o.Reporting_Frequency).strip().upper()) for o in building.idfobjects['Output:Variable']}
    for key in keys.values():
        for variable in variables:
            for frequency in frequencies:
                frequency = str(frequency).capitalize()
                if any((name, variable.upper(), frequency.upper()) in requested for name in (key.upper(), '*')):
                    continue
                building.newidfobject('Output:Variable', Key_Value=key, Variable_Name=variable,
                                      Reporting_Frequency=frequency, Schedule_Name='')
                requested.add((key.upper(), variable.upper(), frequency.upper()))


#: The prefixes of the EMS sensors of the zones of the hooks of the ATHB and of the SET, which a model cannot have twice
_HOOK_SENSOR_PREFIXES = (tuple(_SENSORS) + tuple(_SET_SENSORS) + tuple(_PEOPLE_SENSORS.values())
                         + tuple(_ATHB_PEOPLE_SENSORS.values()))
#: The fields of the People objects that the hooks of the SET read, by input
_PEOPLE_FIELDS = {
    'activity': 'Activity_Level_Schedule_Name',
    'work_efficiency': 'Work_Efficiency_Schedule_Name',
    'clothing_method': 'Clothing_Insulation_Calculation_Method',
    'clothing_method_schedule': 'Clothing_Insulation_Calculation_Method_Schedule_Name',
    'clothing': 'Clothing_Insulation_Schedule_Name',
    'air_speed': 'Air_Velocity_Schedule_Name',
}


def _people_inputs(building, zones: Sequence[str], needed: Sequence[str], pierce: bool = False,
                   hook: str = 'the hook of the SET') -> Dict[str, dict]:
    """The schedules of the People objects of each zone that a hook of the SET reads (task F1), or the hook of the ATHB
    (finding A4-2 of v04): ``{zone: {'activity': name, 'clothing': name, 'clothing_method_schedule': name, 'air_speed':
    name, 'clothing_source': 'schedule', 'dynamic' or 'method', 'occupants': the key of the outputs of its first
    occupant instance}}``.

    :param needed: The inputs that the hook reads from the People objects: 'met', 'clo' and 'air_speed'.
    :param pierce: True if the People objects get the Pierce model, which needs the work efficiency, clothing insulation
        and air velocity schedules (Input Output Reference 25.2, 1.14.2.1.20).
    :param hook: The hook, for the messages.
    :raises ValueError: If a zone has no People object, its People objects have different schedules, or a schedule
        that the hook or the Pierce model needs is missing.
    """
    from accim.sim.targets import resolve_targets
    from accim.utils.people import get_people_objects

    targets = {target.ems_suffix.upper(): target for target in resolve_targets(building)}
    objects = {str(people.Name).strip().upper(): people for people in get_people_objects(building)}
    inputs: Dict[str, dict] = {}
    for zone in zones:
        target = targets.get(str(zone).upper())
        people = [] if target is None else [objects[name.upper()] for name in target.people_names
                                            if name.upper() in objects]
        if not people:
            raise ValueError(f'The zone {zone} has no People object, whose schedules {hook} reads.')
        values = {}
        for name, field in _PEOPLE_FIELDS.items():
            found = list(dict.fromkeys(str(getattr(item, field, '') or '').strip() for item in people))
            if len({value.upper() for value in found}) > 1:
                raise ValueError(f'The People objects of the zone {zone} ({", ".join(str(p.Name) for p in people)}) '
                                 f'have different values of {field.replace("_", " ")} ({found}): {hook} reads one '
                                 f'of each zone.')
            values[name] = found[0]
        source = _CLOTHING_SOURCES.get((values['clothing_method'] or 'ClothingInsulationSchedule').upper())
        if source is None and 'clo' in needed:
            raise ValueError(f"The People objects of the zone {zone} have the clothing insulation calculation method "
                             f"{values['clothing_method']!r}, which {hook} does not read.")
        required = ['activity'] if 'met' in needed else []
        if 'clo' in needed or pierce:
            required += ['clothing'] if source == 'schedule' else []
            required += ['clothing', 'clothing_method_schedule'] if source == 'method' else []
        required += ['air_speed'] if 'air_speed' in needed or pierce else []
        required += ['work_efficiency'] if pierce else []
        missing = [_PEOPLE_FIELDS[name].replace('_', ' ') for name in dict.fromkeys(required) if not values[name]]
        if missing:
            raise ValueError(f'The People objects of the zone {zone} have no {", ".join(missing)}, which '
                             f'{"the Pierce model and " if pierce else ""}{hook} need.')
        inputs[zone] = dict(values, clothing_source=source, occupants=target.sensor_key)
    return inputs


def _add_people_sensors(building, inputs: Dict[str, dict], needed: Sequence[str],
                        prefixes: Optional[Dict[str, str]] = None) -> None:
    """Add the EMS sensors of the inputs of the People objects of each zone that a hook of the SET reads (see
    :class:`SetSetpointHook`), or the hook of the ATHB (``prefixes``, :data:`_ATHB_PEOPLE_SENSORS`): Schedule Value of
    their schedules, and Zone Thermal Comfort Clothing Value of their first occupant instance with the dynamic clothing
    model."""
    prefixes = _PEOPLE_SENSORS if prefixes is None else prefixes
    for zone, values in inputs.items():
        sensors = []
        if 'met' in needed:
            sensors.append(('activity', values['activity'], 'Schedule Value'))
        if 'clo' in needed:
            source = values['clothing_source']
            if source in ('schedule', 'method'):
                sensors.append(('clothing', values['clothing'], 'Schedule Value'))
            if source in ('dynamic', 'method'):
                sensors.append(('clothing_value', values['occupants'], _CLOTHING_VALUE_OUTPUT))
            if source == 'method':
                sensors.append(('clothing_method', values['clothing_method_schedule'], 'Schedule Value'))
        if 'air_speed' in needed:
            sensors.append(('air_speed', values['air_speed'], 'Schedule Value'))
        for name, key, variable in sensors:
            building.newidfobject('EnergyManagementSystem:Sensor', Name=f'{prefixes[name]}_{zone}',
                                  OutputVariable_or_OutputMeter_Index_Key_Name=key,
                                  OutputVariable_or_OutputMeter_Name=variable)


def _output_frequencies(building, output_frequencies: Optional[Sequence[str]]) -> List[str]:
    """The reporting frequencies of the outputs of a hook: those given, or those of the EMS outputs of the model."""
    if output_frequencies is None:
        return _model_output_frequencies(building)
    return [str(frequency).capitalize() for frequency in output_frequencies]


#: The thermal comfort models of the People objects with which EnergyPlus reports the output Zone Thermal Comfort
#: Clothing Value (ThermalComfort.cc of EnergyPlus 25.1, the outputs of the Fanger, Pierce and KSU models)
_CLOTHING_VALUE_MODELS = ('FANGER', 'PIERCE', 'KSU')


def _needs_comfort_model(building, people: Dict[str, dict]) -> bool:
    """Whether the People objects of the zones of a hook of the SET that read the clothing insulation of the dynamic
    clothing model (the sensors ``SET_CloValue_<zone>``) need a thermal comfort model that reports it: True if one of
    the objects with the thermal comfort models of the model (the People objects, or the People:Definition objects of
    EnergyPlus 26.2) has none of :data:`_CLOTHING_VALUE_MODELS`."""
    from accim.sim.people import _comfort_model_targets

    if not any(values['clothing_source'] in ('dynamic', 'method') for values in people.values()):
        return False
    for target in _comfort_model_targets(building):
        models = {str(getattr(target, field) or '').strip().upper() for field in target.fieldnames
                  if field.startswith('Thermal_Comfort_Model_')}
        if not models & set(_CLOTHING_VALUE_MODELS):
            return True
    return False


def people_inputs(building, zones: Optional[Sequence[str]] = None) -> Dict[str, dict]:
    """The schedules of the People objects of the occupied zones of a model from which :func:`set_of_results` takes the
    metabolic rate, the clothing insulation and the air speed of the occupants in each row of the results of a
    simulation, as the hooks of the SET read them in each timestep with ``met``, ``clo`` and ``air_speed`` None (task
    S4 of the review of accim 1.2.0, option (ii), decided on 2026-11-12): ``{zone: {'activity': its activity level
    schedule, 'clothing': its clothing insulation schedule, 'clothing_method_schedule': that of its calculation method,
    'air_speed': its air velocity schedule, 'clothing_source': 'schedule', 'dynamic' (the dynamic clothing model of
    ASHRAE 55) or 'method' (one of them, as the calculation method schedule says), 'occupants': the key of the outputs
    of its first occupant instance, 'key': the key of the outputs of the zone}}``, by the names of the zones in the EMS
    objects ('Block1_Zone1'). :func:`add_people_input_outputs` requests the outputs of these schedules.

    :param building: The model (eppy).
    :param zones: The zones, by their names in the EMS objects; None (the default) for all the occupied zones.
    :raises ValueError: If a zone has no People object, its People objects have different schedules or a clothing
        insulation calculation method that is not read, or a schedule is missing.
    """
    from accim.sim.targets import resolve_targets

    targets = {target.ems_suffix.upper(): target for target in resolve_targets(building)}
    names = [target.ems_suffix for target in targets.values()] if zones is None else [str(zone) for zone in zones]
    found = _people_inputs(building, names, ('met', 'clo', 'air_speed'))
    return {zone: dict(values, key=targets[zone.upper()].zone_name) for zone, values in found.items()}


def add_people_input_outputs(building, output_frequencies: Optional[Sequence[str]] = None) -> Dict[str, dict]:
    """Request the outputs of EnergyPlus from which :func:`set_of_results` calculates the SET of pythermalcomfort of
    the occupied zones of a model with the inputs of the occupants of their People objects in each row (task S4 of the
    review of accim 1.2.0, option (ii): the reference SET of the causal band of comfort standard 24 in the simulations
    of any comfort model, :func:`accim.data.postprocessing.indoor_adaptation.table_indicators` with
    ``pythermalcomfort_set='people'``):

    - *Zone Mean Air Temperature*, *Zone Mean Radiant Temperature* and *Zone Air Relative Humidity* of each zone;
    - the *Schedule Value* of the activity level, clothing insulation and air velocity schedules of its People objects
      (and of their clothing insulation calculation method schedule, with CalculationMethodSchedule);
    - with the dynamic clothing model of ASHRAE 55, *Zone Thermal Comfort Clothing Value* of its occupants, which
      EnergyPlus reports for the People objects with the Fanger, Pierce or KSU model.

    The outputs that the model requests already (with their key or '*') are not requested again.
    :func:`accim.sim.people.add_thermal_comfort_outputs` calls it with ``occupant_inputs=True``. They are the outputs
    of EnergyPlus of each row, for the simulations of any model; the models of the hooks of the SET report, besides,
    the inputs of the SET of each zone as the hook used them in each timestep (since 2026-12-23:
    :func:`set_input_outputs`, with the metabolic rate in met), from which ``SET_<zone>`` is calculated again without
    this function.

    :param building: The model (eppy), changed in place.
    :param output_frequencies: The reporting frequencies of the outputs ('timestep', 'hourly'...); None (the default)
        for those of the EMS outputs of the model (those of the ACCIS), or hourly if it has none.
    :return: The schedules of the People objects of each zone (:func:`people_inputs`).
    :raises ValueError: Before changing anything, if the model has no occupants, :func:`people_inputs` raises it, or,
        with the dynamic clothing model, an object of the occupants has none of the Fanger, Pierce and KSU models (add
        one with :func:`accim.sim.people.add_thermal_comfort_model`).
    """
    inputs = people_inputs(building)
    if not inputs:
        raise ValueError('The model has no occupants (People objects), whose inputs these outputs are.')
    if _needs_comfort_model(building, inputs):
        raise ValueError('The clothing insulation of the dynamic clothing model of ASHRAE 55 is the output Zone '
                         'Thermal Comfort Clothing Value, which EnergyPlus reports for the People objects with the '
                         'Fanger, Pierce or KSU model: add one with '
                         "accim.sim.people.add_thermal_comfort_model(building, 'Pierce') (or with "
                         'add_thermal_comfort_outputs).')
    frequencies = _output_frequencies(building, output_frequencies)
    _add_zone_output_variables(building, {zone: values['key'] for zone, values in inputs.items()},
                               _SET_ZONE_VARIABLES, frequencies)
    schedules: Dict[str, str] = {}
    occupants: Dict[str, str] = {}
    for zone, values in inputs.items():
        source = values['clothing_source']
        names = [values['activity'], values['air_speed']]
        names += [values['clothing']] if source in ('schedule', 'method') else []
        names += [values['clothing_method_schedule']] if source == 'method' else []
        schedules.update({name.upper(): name for name in names})
        if source in ('dynamic', 'method'):
            occupants[zone] = values['occupants']
    _add_zone_output_variables(building, schedules, ['Schedule Value'], frequencies)
    _add_zone_output_variables(building, occupants, [_CLOTHING_VALUE_OUTPUT], frequencies)
    return inputs


def _ems_fallback_arguments(ems_fallback: bool, ems_relaxation: Optional[float], ems_slope: Optional[float],
                            tr_mode: str, air_speed_heating: Optional[float]
                            ) -> Tuple[Optional[float], Optional[float]]:
    """The relaxation and the slope of the fallback of the EMS of the setpoints of the SET
    (:mod:`accim.sim.ems.set_feedback`; :func:`apply_set_setpoints` and :func:`apply_sun2026_setpoints` with
    ``ems_fallback``), with their defaults, checked with the arguments of the hook that the fallback needs; (None,
    None) without the fallback.

    :raises ValueError: With the fallback, if ``tr_mode`` is not 'zone', ``air_speed_heating`` is given, or the
        relaxation or the slope is not valid; without it, if the relaxation or the slope is given.
    """
    from accim.sim.ems.set_feedback import DEFAULT_RELAXATION, DEFAULT_SLOPE

    if not ems_fallback:
        if ems_relaxation is not None or ems_slope is not None:
            raise ValueError('ems_relaxation and ems_slope are those of the fallback of the EMS: give them with '
                             'ems_fallback=True.')
        return None, None
    if tr_mode != 'zone':
        raise ValueError("The fallback of the EMS (ems_fallback) takes the SET of the Pierce model of EnergyPlus, "
                         "with the mean radiant temperature of each zone: it needs tr_mode='zone'.")
    if air_speed_heating is not None:
        raise ValueError('The fallback of the EMS (ems_fallback) takes the SET of the Pierce model of EnergyPlus, '
                         'with the air velocity schedule of the People objects in both setpoints: it cannot take '
                         'air_speed_heating.')
    ems_relaxation = DEFAULT_RELAXATION if ems_relaxation is None else _check_number('ems_relaxation', ems_relaxation)
    ems_slope = DEFAULT_SLOPE if ems_slope is None else _check_number('ems_slope', ems_slope)
    if not 0 < ems_relaxation <= 1:
        raise ValueError(f'ems_relaxation must be greater than 0 and not greater than 1, not {ems_relaxation!r}.')
    if ems_slope <= 0:
        raise ValueError(f'ems_slope must be greater than 0, not {ems_slope!r}.')
    return ems_relaxation, ems_slope


def apply_set_setpoints(building, set_cooling_setpoint: float, set_heating_setpoint: float,
                        met: Optional[float] = None, clo: Optional[float] = None, air_speed: Optional[float] = None,
                        position: Optional[str] = None, tolerance_k: float = 0.1, max_iterations: int = 20,
                        temperature_range: Optional[Tuple[float, float]] = None, method: str = 'table',
                        output_frequencies: Optional[Sequence[str]] = None,
                        tr_mode: str = 'equal_air', air_speed_heating: Optional[float] = None,
                        ems_fallback: bool = False, ems_relaxation: Optional[float] = None,
                        ems_slope: Optional[float] = None) -> SetSetpointHook:
    """Prepare a model with the ACCIS (temperature setpoints, with full air-conditioning or in mixed mode, as
    :func:`apply_athb_setpoints`)
    for the setpoints of the standard effective temperature (SET), and return the hook that sets them
    (:class:`SetSetpointHook`, proposal A6, and tasks G3 and F1 of the review of accim 1.2.0).

    Its zones get the EMS sensors ``SET_MAT_<zone>``, ``SET_MRT_<zone>`` and ``SET_RH_<zone>`` (mean air temperature, mean
    radiant temperature and relative humidity), the outputs of these variables of EnergyPlus (*Zone Mean Air
    Temperature*, *Zone Mean Radiant Temperature* and *Zone Air Relative Humidity*, with which :func:`set_of_results`
    calculates the SET of the zones after the simulation), and, with either method, the global variables and outputs
    ``SET_<zone>`` (the SET of the zone, averaged; with ``method='table'`` since 2026-12-23), ``SET Heating
    Setpoint_<zone>`` and ``SET Cooling Setpoint_<zone>`` (the setpoints of the SET, °C of SET, averaged: the global
    variables ``SET_H_SP_<zone>`` and ``SET_C_SP_<zone>``, since 2026-12-23; :func:`set_zone_outputs`),
    ``SETsaturated_<zone>`` (the hours in which a setpoint is at a limit of ``temperature_range``, summed), the
    inputs of the SET of the zone as the hook uses them (``SET Input Air Temperature_<zone>``, ``SET Input Mean
    Radiant Temperature_<zone>``, ``SET Input Air Speed_<zone>``, ``SET Input Relative Humidity_<zone>``, ``SET Input
    Metabolic Rate_<zone>``, ``SET Input Clothing Insulation_<zone>`` and ``SET Input Posture_<zone>``, averaged, since
    2026-12-23: :data:`SET_INPUT_OUTPUTS`, :func:`set_input_outputs`) and
    ``HookRH_<zone>`` (the relative humidity that the hook reads in each timestep, %, averaged: see
    :func:`apply_athb_setpoints`), and the
    program ``ApplyHookSetpoints_<zone>`` with which the hook gives its setpoints to the ACCIS
    (:mod:`accim.sim.ems.hook_setpoints`; see :func:`apply_athb_setpoints`). The model also keeps the arguments of the
    hook (since accim 1.2.0: the EMS program ``HookArguments``, which nothing runs,
    :mod:`accim.sim.ems.hook_arguments`), with which :func:`hook_from_model` and :func:`hook_from_file` make the hook
    again and which :func:`modify_set_setpoints` changes. The setpoints of the SET have no
    default: they are those of the study; so the metabolic rate, the clothing insulation and the air speed, unless
    the hook reads them from the People object of each zone in each timestep (None, with ``method='bisection'``: the
    zones then get the EMS sensors of their schedules, ``SET_Act_<zone>``,
    ``SET_Clo_<zone>`` or ``SET_CloValue_<zone>`` and ``SET_CloMethod_<zone>``, and ``SET_Vel_<zone>``, see
    :class:`SetSetpointHook`). With ``clo`` None and the clothing insulation of the dynamic clothing model in a zone
    (the Clothing Insulation Calculation Method DynamicClothingModelASHRAE55, or CalculationMethodSchedule), the People
    objects get the Pierce model (:func:`accim.sim.people.add_thermal_comfort_model`) unless they all have the Fanger,
    Pierce or KSU model, since EnergyPlus reports the clothing insulation that the sensors ``SET_CloValue_<zone>``
    read (*Zone Thermal Comfort Clothing Value*) only with them, and stops before the simulation otherwise (finding A3
    of the self-audit of 2026-11-11). The model must be simulated with the backend of the Python API and the hook
    (``run_ep(backend='api')``, which makes the hook of each model from the arguments that it keeps; or
    ``run_ep(backend='api', hooks=[hook])``): without it, its setpoints are those of the ACCIS (and ``SET_<zone>`` and
    the outputs of the setpoints of the SET are 0), unless the model has the fallback of the EMS.

    With ``ems_fallback`` (since 2026-12-10; as that of comfort standard 24 of :func:`apply_sun2026_setpoints`), the
    model also gets a feedback in the EMS on the SET of the previous timestep that EnergyPlus calculates
    (:mod:`accim.sim.ems.set_feedback`: that of the Pierce model, which the People objects get, with the output of its
    SET, ``Zone Thermal Comfort Pierce Model Standard Effective Temperature``), which gives the setpoints when the hook
    does not. The model then runs with EnergyPlus alone (``run_ep`` with the EMS backend, the backend of the API
    without the hook, and the parametric module, which then simulates it as the models of the other parameters types),
    with setpoints that follow those of the hook with a delay of one timestep and the difference between the SET of
    the Pierce model of EnergyPlus and that of pythermalcomfort (small up to about 1.05 met, and about 1 K of SET at
    1.2 met: section 4.9.2 of the detailed use); the setpoint far from the zone is an extrapolation with
    ``ems_slope`` (the measurement against the hook is in :mod:`accim.sim.ems.set_feedback`). ``SET_<zone>`` is then
    the SET of EnergyPlus of the previous timestep, and the feedback sets the outputs of the setpoints of the SET, as
    the hook does. The SET of EnergyPlus is that of the schedules of the People
    objects and of the conditions of each zone, so the fallback is for the hook that reads them: it needs ``met``,
    ``clo`` and ``air_speed`` None (:func:`accim.sim.apmv.set_pmv_input_parameters` sets those schedules),
    ``method='bisection'``, ``tr_mode='zone'`` and no ``air_speed_heating``. With the hook (the backend of the API),
    the model with the fallback gives the results of the model without it.

    :param building: The model (eppy), changed in place.
    :param met: The metabolic rate (met), or None for that of the People objects (with ``method='bisection'``); and so
        ``clo`` and ``air_speed``.
    :param method: 'table' (the default) or 'bisection' (see :class:`SetSetpointHook`).
    :param output_frequencies: The reporting frequencies of the outputs ('timestep', 'hourly'...); None (the default)
        for those of the EMS outputs of the model (those of the ACCIS), or hourly if it has none.
    :param tr_mode: 'equal_air' (the default: the setpoints are the operative temperatures whose SET is that of the
        setpoint with the mean radiant temperature equal to the air temperature) or 'zone' (with
        ``method='bisection'``: the air temperatures whose SET is that of the setpoint with the mean radiant
        temperature of the zone, given to the thermostats of the ACCIS as operative temperatures, see
        :class:`SetSetpointHook`).
    :param air_speed_heating: The air speed of the heating setpoint (m/s), for the fans that the occupants control:
        None (the default) for that of the cooling setpoint (``air_speed``, or that of the People objects); see
        :class:`SetSetpointHook`.
    :param ems_fallback: True to add the feedback of the EMS (see above and :mod:`accim.sim.ems.set_feedback`), with
        which the model runs with EnergyPlus alone too; it takes the inputs of the occupants of the People objects and
        the conditions of the zones, so it needs ``met``, ``clo`` and ``air_speed`` None, ``method='bisection'``,
        ``tr_mode='zone'`` and no ``air_speed_heating``.
    :param ems_relaxation: With ``ems_fallback``, the fraction of the way to its estimate that each setpoint goes in
        each timestep: None for :data:`accim.sim.ems.set_feedback.DEFAULT_RELAXATION` (0.5).
    :param ems_slope: With ``ems_fallback``, the growth of the SET per K of operative temperature with which the
        setpoints are estimated (K/K): None for :data:`accim.sim.ems.set_feedback.DEFAULT_SLOPE` (1.0).
    :return: The hook, with the other arguments, and the keys of the zones in the outputs (``hook.keys``).
    :raises ValueError: If the model has no ACCIS of accim 1.0.0 or later, has already the objects of
        the SET or of the ATHB (both would set the same thermostats), has not the People objects whose inputs the hook
        reads (or, when they get the Pierce model, the schedules that it needs, or an empty field for it), or has EMS
        objects of its own whose names it cannot share with those of the hook (:mod:`accim.sim.ems.own_names`, since
        2026-12-29); or if an argument is not valid (with ``ems_fallback``, those of a hook that does not read the
        inputs of the occupants from the People objects with the mean radiant temperature of the zones).
    """
    call = dict(locals())
    if ems_fallback:
        # The SET of the fallback is that of EnergyPlus, with the schedules of the People objects and the mean radiant
        # temperature of each zone: the hook must be the one that reads them, so that the setpoints of the fallback
        # follow its own. All the arguments that it cannot take, in one message
        given = [f'{name}={value!r}' for name, value in (('met', met), ('clo', clo), ('air_speed', air_speed),
                                                         ('air_speed_heating', air_speed_heating))
                 if value is not None]
        given += [f'{name}={value!r}' for name, value, needed in (('method', method, 'bisection'),
                                                                  ('tr_mode', tr_mode, 'zone')) if value != needed]
        if given:
            raise ValueError(f"The fallback of the EMS (ems_fallback) takes the SET of the Pierce model of EnergyPlus, "
                             f"with the metabolic rate, the clothing insulation and the air speed of the schedules of "
                             f"the People objects and the mean radiant temperature of each zone: it needs the hook "
                             f"that reads them (method='bisection' and tr_mode='zone', with met, clo, air_speed and "
                             f"air_speed_heating None), not {', '.join(given)}. "
                             f"accim.sim.apmv.set_pmv_input_parameters sets those schedules.")
    ems_relaxation, ems_slope = _ems_fallback_arguments(ems_fallback, ems_relaxation, ems_slope, tr_mode,
                                                        air_speed_heating)
    keys = _model_zones(building, 'the SET', _HOOK_SENSOR_PREFIXES, running_mean=False)
    needed = [name for name, value in (('met', met), ('clo', clo), ('air_speed', air_speed)) if value is None]
    people = _people_inputs(building, list(keys), needed) if needed else {}
    # The clothing insulation of the dynamic clothing model is an output of the thermal comfort models of EnergyPlus
    # (finding A3 of the self-audit of 2026-11-11), which the People objects need for the sensors SET_CloValue_<zone>;
    # the fallback of the EMS reads the SET of the Pierce model
    pierce = bool(ems_fallback) or ('clo' in needed and _needs_comfort_model(building, people))
    if pierce:
        people = _people_inputs(building, list(keys), needed, pierce=True)
    hook = SetSetpointHook(list(keys), set_cooling_setpoint=set_cooling_setpoint,
                           set_heating_setpoint=set_heating_setpoint, met=met, clo=clo, air_speed=air_speed,
                           position=position, tolerance_k=tolerance_k, max_iterations=max_iterations,
                           temperature_range=temperature_range, method=method, tr_mode=tr_mode,
                           clothing_sources={zone: values['clothing_source'] for zone, values in people.items()},
                           air_speed_heating=air_speed_heating)
    hook.keys = dict(keys)
    hook.people = {zone: dict(values, key=keys[zone]) for zone, values in people.items()}
    check_own_ems_names(building, lambda model: apply_set_setpoints(**{**call, 'building': model}))
    if pierce:
        from accim.sim.people import add_thermal_comfort_model

        # It raises its errors before changing anything
        add_thermal_comfort_model(building, 'Pierce')
    frequencies = _output_frequencies(building, output_frequencies)
    # The SET of each zone and the setpoints of the SET, with either method (since 2026-12-23)
    _add_hook_objects(building, keys, _SET_SENSORS, _SET_OUTPUTS, frequencies, summed=_SET_SUMMED_OUTPUTS,
                      named=_set_named_outputs())
    _add_people_sensors(building, people, needed)
    _add_zone_output_variables(building, keys, _SET_ZONE_VARIABLES, frequencies)
    if ems_fallback:
        from accim.sim.ems.set_feedback import set_set_feedback_code
        from accim.sim.people import PIERCE_SET_OUTPUT

        # The SET of EnergyPlus that the feedback reads is an output of the model too (as with comfort standard 24);
        # the feedback skips the timesteps with an activity level of 0 or less, as the hook, and has no causal TSV
        occupants = {zone: values['occupants'] for zone, values in people.items()}
        _add_zone_output_variables(building, occupants, [PIERCE_SET_OUTPUT], frequencies)
        set_set_feedback_code(building, occupants, hook.set_heating_setpoint, hook.set_cooling_setpoint, None,
                              ems_relaxation, ems_slope, hook.temperature_range, None, None,
                              activity_prefix=_PEOPLE_SENSORS['activity'],
                              setpoint_prefixes=tuple(SET_SETPOINT_OUTPUTS.values()))
    # The model keeps the arguments of its hook, with which it can be made again (hook_from_model), with those of the
    # feedback, which modify_set_setpoints writes again with them
    _keep_arguments(building, hook, ems_fallback=1 if ems_fallback else None, ems_relaxation=ems_relaxation,
                    ems_slope=ems_slope)
    return hook


def sun2026_zone_outputs(zone: str) -> List[str]:
    """The names of the outputs of comfort standard 24 of a zone (:func:`apply_sun2026_setpoints`): its SET, its causal
    TSV, the setpoints of the SET of its comfort mode (``SET Heating Setpoint_<zone>`` and ``SET Cooling
    Setpoint_<zone>``, :data:`SET_SETPOINT_OUTPUTS`), its occupied hours within the band of TSV and its hours with a
    setpoint at a limit of the range of the bisection."""
    return [f'{prefix}_{zone}' for prefix in (*_SET_OUTPUTS, *_SUN2026_OUTPUTS, *SET_SETPOINT_OUTPUTS, _SUN2026_HOURS,
                                              *_SET_SUMMED_OUTPUTS)]


def apply_sun2026_setpoints(building, comfort_mode: Any = 1, category: int = 80, tsv_limit: Optional[float] = None,
                            set_offset: Optional[float] = None, tr_mode: str = 'zone', position: Optional[str] = None,
                            tolerance_k: float = 0.05, max_iterations: int = 20,
                            temperature_range: Optional[Tuple[float, float]] = None,
                            output_frequencies: Optional[Sequence[str]] = None,
                            air_speed_heating: Optional[float] = None, ems_fallback: bool = False,
                            ems_relaxation: Optional[float] = None,
                            ems_slope: Optional[float] = None) -> Sun2026SetpointHook:
    """Prepare a model with the ACCIS (temperature setpoints, with full air-conditioning or in mixed mode, as
    :func:`apply_set_setpoints`)
    for comfort standard 24, INT Sun2026 SET (the causal SET model of Sun, Brager & Schiavon, 2026, Energy and
    Buildings 370, 118097; task F1 of block F, with the decisions of the author of 2026-11-10 in
    ``notes/decisions.md``), and return its hook (:class:`Sun2026SetpointHook`), which the backend of the Python API
    runs (``run_ep(backend='api')``, with the hook made from the arguments that the model keeps, or
    ``run_ep(backend='api', hooks=[hook])``).

    The setpoints of the SET of its comfort mode (:func:`sun2026_set_setpoints`: the band of TSV ±tsv_limit, 19.1 and
    28.2 °C with 0.5, or the neutral SET of 23.6 °C ± ``set_offset``) are inverted by bisection in each timestep (to
    0.05 K by default, with the setpoints of the thermostats within 10 to 40 °C) with the relative humidity of each
    zone, by default its mean radiant temperature (``tr_mode='zone'``: the air temperatures found are given to the
    thermostats of the ACCIS as the operative temperatures (air + mean radiant temperature)/2), and the metabolic rate,
    clothing insulation and air speed of the schedules of its People object (with its Clothing Insulation Calculation
    Method, which :func:`accim.sim.people.set_clothing_method` sets: a schedule or the dynamic clothing model of ASHRAE
    55; the fans are those of the air velocity schedule). Its zones get the objects of :func:`apply_set_setpoints` with
    ``method='bisection'`` and the inputs of the People objects (with ``SETsaturated_<zone>``, and, since 2026-12-23,
    with the setpoints of the SET of the comfort mode, ``SET Heating Setpoint_<zone>`` and ``SET Cooling
    Setpoint_<zone>``, and with the inputs of the SET of the zone as the hook uses them, ``SET Input Air
    Temperature_<zone>``... (:func:`set_input_outputs`), beside the SET of the zone, ``SET_<zone>``: the data of the
    causal comfort zone, in the results of the simulations with the hook), the outputs
    ``TSV_causal_<zone>`` (averaged) and ``HoursInCausalBand_<zone>`` (summed, hours) of the hook
    (:func:`sun2026_zone_outputs`), and the People objects get
    the Pierce model (:func:`accim.sim.people.add_thermal_comfort_model`) and the output of its SET,
    ``Zone Thermal Comfort Pierce Model Standard Effective Temperature``, for the comparison of the SET of EnergyPlus
    with that of accim (``notes/decisions.md``, task E-F1). The minimum and maximum of the setpoints of the zones
    (``heating_setpoint_minimum`` and ``cooling_setpoint_maximum`` of B5) bound its setpoints after the inversion: give
    them before this function, which reads the minimums for the warning of the hook (see
    :class:`Sun2026SetpointHook`). The EMS backend cannot run the hook; with ``ems_fallback`` (since accim 1.2.0, way
    (a) of v03 A6), the model also gets a feedback in the EMS on the SET of the previous timestep that EnergyPlus
    calculates (:mod:`accim.sim.ems.set_feedback`), which gives the setpoints when the hook does not: the model then
    runs with the EMS backend (and with the backend of the API without the hook), with setpoints that follow those of
    the hook with a delay of one timestep and the difference between the SET of the Pierce model of EnergyPlus and that
    of pythermalcomfort. The comfort temperature and the applicability limits of the zones stay those of their comfort
    standard, whose setpoints the zones have in the timesteps without those of the hook or of the feedback.

    :class:`accim.sim.accis.AddAccis` writes the output IDFs of comfort standard 24 with this function and the fallback
    (``comfort_standard=[24]``, since 2026-12-10; before, it did not take it, and the model was generated with another
    comfort standard and prepared with this function, which is still the way to have its setpoints over those of that
    comfort standard): their zones have comfort standard 24, whose EMS code gives them their static setpoints
    (:mod:`accim.sim.ems.static_setpoints`) in those timesteps, with neither a comfort temperature nor applicability
    limits. :func:`check_sun2026_model` checks a model for this function without changing it.

    :param building: The model (eppy), changed in place.
    :param comfort_mode: 1 or 'SET band' (the default), or 2 or 'SET neutral +/- offset'.
    :param category: 80 (the default) or 90: both give the band of TSV ±0.5 of the paper.
    :param tsv_limit: The half-width of the band of TSV: None for 0.5; 0.7 and 1.0 are a linear extrapolation of the
        model, with a warning.
    :param set_offset: With comfort mode 2, the offset of the setpoints from the neutral SET (K of SET).
    :param tr_mode: 'zone' (the default) or 'equal_air' (the mean radiant temperature equal to the air temperature).
    :param position: The posture of the SET, or None (the default) for 'sitting' with 1.2 met or less and 'standing'
        above it, with the metabolic rate of each timestep. The SET of the database with which the model was built (the
        ASHRAE Global Thermal Comfort Database II, version 2.1) was calculated with ``set_tmp`` of pythermalcomfort,
        the SET of this hook, with its default posture, standing (the reference SET of the causal band: decided on
        2026-11-12, ``notes/decisions.md``): 'standing' gives the SET as the database calculated it, 0.03 to 0.07 K
        above that of the occupants sitting.
    :param tolerance_k: The largest width of the interval of the bisection (K), 0.05 by default.
    :param max_iterations: The largest number of iterations of the bisection.
    :param temperature_range: The range of the setpoints of the operative temperature (°C), 10 to 40 °C by default,
        within which the bisection looks for them (with ``tr_mode='zone'``, for their air temperatures, from 2·low − MRT
        to 2·high − MRT; see :class:`SetSetpointHook`).
    :param output_frequencies: The reporting frequencies of the outputs; None (the default) for those of the EMS outputs
        of the model.
    :param air_speed_heating: The air speed of the heating setpoint (m/s), for the fans that the occupants control
        (0.1 for still air): the air velocity schedule of the People objects is then the air speed that the occupants
        can have with their fans, with which the hook inverts the cooling setpoint; it inverts the heating setpoint
        with ``air_speed_heating``, and the SET of each zone (with its causal TSV and its hours within the band) is
        that without the fans while it is not above the cooling setpoint of the SET, and that with them otherwise (see
        :class:`SetSetpointHook`). None (the default): the air speed of the People objects in both setpoints and in
        the SET of the zone (decision 5 of the author of 2026-11-10), with which a schedule of fans raises the heating
        setpoint as well as the cooling one.
    :param ems_fallback: True to add the feedback of the EMS (see above and :mod:`accim.sim.ems.set_feedback`), with
        which the model runs with the EMS backend too; it takes the conditions of the zones, as ``tr_mode='zone'``, and
        the air velocity schedule of the People objects, so it needs ``tr_mode='zone'`` and no ``air_speed_heating``.
    :param ems_relaxation: With ``ems_fallback``, the fraction of the way to its estimate that each setpoint goes in
        each timestep: None for :data:`accim.sim.ems.set_feedback.DEFAULT_RELAXATION` (0.5, with which the feedback
        converges where the SET grows by less than 4 K per K of operative temperature).
    :param ems_slope: With ``ems_fallback``, the growth of the SET per K of operative temperature with which the
        setpoints are estimated (K/K): None for :data:`accim.sim.ems.set_feedback.DEFAULT_SLOPE` (1.0, about that with
        still air).
    :return: The hook, with the keys of the zones in the outputs (``hook.keys``).
    :raises ValueError: If the model has no ACCIS of accim 1.0.0 or later, has already the objects of
        the SET or of the ATHB, has EMS objects of its own whose names it cannot share with those of the hook
        (:mod:`accim.sim.ems.own_names`, since 2026-12-29), its People objects have not the schedules that the hook and
        the Pierce model need (or no empty field for the Pierce model), or an argument is not valid.
    """
    call = dict(locals())
    from accim.sim.ems.set_feedback import set_set_feedback_code
    from accim.sim.ems.setpoint_limits import zone_limits
    from accim.sim.people import PIERCE_SET_OUTPUT, add_thermal_comfort_model

    ems_relaxation, ems_slope = _ems_fallback_arguments(ems_fallback, ems_relaxation, ems_slope, tr_mode,
                                                        air_speed_heating)
    keys = _model_zones(building, 'comfort standard 24 (INT Sun2026 SET)', _HOOK_SENSOR_PREFIXES, running_mean=False)
    needed = ['met', 'clo', 'air_speed']
    people = _people_inputs(building, list(keys), needed, pierce=True)
    limits = zone_limits(building)
    hook = Sun2026SetpointHook(list(keys), comfort_mode=comfort_mode, category=category, tsv_limit=tsv_limit,
                               set_offset=set_offset, tr_mode=tr_mode, position=position, tolerance_k=tolerance_k,
                               max_iterations=max_iterations, temperature_range=temperature_range,
                               heating_minimums={zone: limits.get(zone, {}).get('AHSTmin') for zone in keys},
                               clothing_sources={zone: values['clothing_source'] for zone, values in people.items()},
                               air_speed_heating=air_speed_heating)
    hook.keys = dict(keys)
    hook.people = {zone: dict(values, key=keys[zone]) for zone, values in people.items()}
    check_own_ems_names(building, lambda model: apply_sun2026_setpoints(**{**call, 'building': model}))
    # The Pierce model first: add_thermal_comfort_model raises its errors before changing anything
    add_thermal_comfort_model(building, 'Pierce')
    frequencies = _output_frequencies(building, output_frequencies)
    _add_hook_objects(building, keys, _SET_SENSORS, {**_SET_OUTPUTS, **_SUN2026_OUTPUTS}, frequencies,
                      summed={_SUN2026_HOURS: 'H', **_SET_SUMMED_OUTPUTS}, named=_set_named_outputs())
    _add_people_sensors(building, people, needed)
    _add_zone_output_variables(building, keys, _SET_ZONE_VARIABLES, frequencies)
    occupants = {zone: values['occupants'] for zone, values in people.items()}
    _add_zone_output_variables(building, occupants, [PIERCE_SET_OUTPUT], frequencies)
    if ems_fallback:
        # The feedback skips the timesteps with an activity level of 0 or less, as the hook (finding A5)
        set_set_feedback_code(building, occupants, hook.set_heating_setpoint, hook.set_cooling_setpoint, hook.band,
                              ems_relaxation, ems_slope, hook.temperature_range, SUN2026_TSV_SLOPE,
                              SUN2026_TSV_INTERCEPT, activity_prefix=_PEOPLE_SENSORS['activity'],
                              setpoint_prefixes=tuple(SET_SETPOINT_OUTPUTS.values()))
    # The model keeps the arguments of its hook (hook_from_model), with those of the feedback, which
    # modify_set_setpoints writes again with them
    _keep_arguments(building, hook, ems_fallback=1 if ems_fallback else None, ems_relaxation=ems_relaxation,
                    ems_slope=ems_slope)
    return hook


def check_sun2026_arguments(tsv_limit: Any = None, set_offset: Any = None, ems_relaxation: Any = None,
                            ems_slope: Any = None) -> None:
    """Check the arguments of comfort standard 24 that :class:`accim.sim.accis.AddAccis` takes for its output IDFs
    (since 2026-12-10; those of :func:`apply_sun2026_setpoints`), each one by itself and before any model is read.
    The warning of a band of TSV that the paper does not publish is not given here: the function that prepares each
    model gives it.

    :param tsv_limit: The half-width of the band of TSV, or None for that of the paper.
    :param set_offset: The offset of the setpoints of comfort mode 2 from the neutral SET (K of SET), or None.
    :param ems_relaxation: The relaxation of the feedback of the EMS, or None for its default.
    :param ems_slope: The slope of the feedback of the EMS (K/K), or None for its default.
    :raises ValueError: If one is not valid.
    """
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        sun2026_set_setpoints(1, tsv_limit)
        if set_offset is not None:
            sun2026_set_setpoints(2, tsv_limit, set_offset)
    _ems_fallback_arguments(True, ems_relaxation, ems_slope, 'zone', None)


def check_sun2026_model(building) -> None:
    """Check that a model with the ACCIS can be prepared for comfort standard 24 with the fallback of the EMS
    (:func:`apply_sun2026_setpoints` with ``ems_fallback=True``), without changing it:
    :class:`accim.sim.accis.AddAccis` checks each input IDF with it before it writes any output IDF of comfort standard
    24 (since 2026-12-10).

    :param building: The model (eppy), with the ACCIS.
    :raises ValueError: As :func:`apply_sun2026_setpoints`, for what depends on the model only: it has no ACCIS of accim
        1.0.0 or later, has already the objects of the SET or of the ATHB, or its People objects have not the schedules
        that the hook and the Pierce model need (or no empty field for the Pierce model).
    """
    from accim.sim.people import _comfort_model_changes

    keys = _model_zones(building, 'comfort standard 24 (INT Sun2026 SET)', _HOOK_SENSOR_PREFIXES, running_mean=False)
    _people_inputs(building, list(keys), ['met', 'clo', 'air_speed'], pierce=True)
    # The changes of the Pierce model, which are not made
    _comfort_model_changes(building, ['Pierce'])


# The arguments of the hooks that the models keep (since accim 1.2.0) ------------------------------------------------

#: The classes of the hooks whose arguments the models keep, by their kind (the argument ``kind``,
#: :attr:`SetSetpointHook.kept_kind`); that of the PMV, defined below, is added after its class
_KEPT_HOOKS: Dict[int, type] = {SetSetpointHook.kept_kind: SetSetpointHook,
                                Sun2026SetpointHook.kept_kind: Sun2026SetpointHook,
                                AthbSetpointHook.kept_kind: AthbSetpointHook}
#: The functions that prepare the models of each kind of hook, which write the arguments that the models keep
_KEPT_FUNCTIONS = {1: 'apply_set_setpoints', 2: 'apply_sun2026_setpoints', 3: 'apply_athb_setpoints',
                   4: 'apply_pmv_hook_setpoints'}
#: The setpoints of the SET of :func:`apply_set_setpoints`, and the two numbers with which :func:`modify_set_setpoints`
#: also takes them, their midpoint and the width of their band, which the model keeps beside them while they hold
_SET_PAIR = ('set_heating_setpoint', 'set_cooling_setpoint')
_SET_MIDPOINT_AND_BAND = ('set_midpoint', 'set_band')
#: The arguments that :func:`modify_set_setpoints` (kinds 1 and 2), :func:`modify_athb_setpoints` (3) and
#: :func:`modify_pmv_hook_setpoints` (4) change, by the kind of the hook
_MODIFIED_ARGUMENTS = {
    1: ('set_cooling_setpoint', 'set_heating_setpoint', 'set_midpoint', 'set_band', 'met', 'clo', 'air_speed',
        'air_speed_heating', 'position', 'tolerance_k', 'max_iterations', 'temperature_range', 'ems_relaxation',
        'ems_slope'),
    2: ('comfort_mode', 'category', 'tsv_limit', 'set_offset', 'air_speed_heating', 'position', 'tolerance_k',
        'max_iterations', 'temperature_range', 'ems_relaxation', 'ems_slope'),
    3: ('athb_cooling_setpoint', 'athb_heating_setpoint', 'met', 'air_speed', 'clo', 'tolerance_k', 'max_iterations',
        'temperature_range'),
    4: ('pmv_cooling_setpoint', 'pmv_heating_setpoint', 'met', 'clo', 'air_speed', 'relative_air_speed',
        'tolerance_k', 'max_iterations', 'temperature_range'),
}
#: The function that changes the arguments that the models of each kind of hook keep
_MODIFY_FUNCTIONS = {1: 'modify_set_setpoints', 2: 'modify_set_setpoints', 3: 'modify_athb_setpoints',
                     4: 'modify_pmv_hook_setpoints'}
#: The setpoints of the hooks of the ATHB and of the PMV in the arguments that their models keep, (heating, cooling),
#: and what they are setpoints of, for the messages
_PMV_PAIRS = {3: ('athb_heating_setpoint', 'athb_cooling_setpoint'),
              4: ('pmv_heating_setpoint', 'pmv_cooling_setpoint')}
_PMV_PAIR_NAMES = {3: 'the ATHB', 4: 'the PMV of the hook'}


def _kept_value(values: Mapping[str, Any], name: str) -> Any:
    """An argument that a model keeps and its hook needs."""
    from accim.sim.ems.hook_arguments import PROGRAM

    value = values.get(name)
    if value is None:
        raise ValueError(f'The arguments of the hook that the model keeps (the EMS program {PROGRAM}) have no {name}.')
    return value


def _kept_choice(values: Mapping[str, Any], name: str, required: bool = True) -> Optional[str]:
    """The value of an argument that a model keeps by its number (:data:`_KEPT_CODES`); None without it, if the hook
    does not need it."""
    number = _kept_value(values, name) if required else values.get(name)
    if number is None:
        return None
    for value, code in _KEPT_CODES[name].items():
        if number == code:
            return value
    raise ValueError(f'The {name} that the model keeps is {number!r}, not one of {_KEPT_CODES[name]}.')


def _kept_iterations(values: Mapping[str, Any]) -> Any:
    """The iterations of the bisection that a model keeps (``max_iterations``), as an integer when they are one."""
    iterations = _kept_value(values, 'max_iterations')
    if isinstance(iterations, float) and iterations.is_integer():
        iterations = int(iterations)
    return iterations


def _kept_common_arguments(values: Mapping[str, Any]) -> Dict[str, Any]:
    """The arguments that the hooks of the SET share, of those that a model keeps
    (:meth:`SetSetpointHook.kept_arguments`), as their classes take them."""
    return {
        'met': values.get('met'),
        'clo': values.get('clo'),
        'air_speed': values.get('air_speed'),
        'air_speed_heating': values.get('air_speed_heating'),
        'position': _kept_choice(values, 'position', required=False),
        'tolerance_k': _kept_value(values, 'tolerance_k'),
        'max_iterations': _kept_iterations(values),
        'temperature_range': (_kept_value(values, 'temperature_low'), _kept_value(values, 'temperature_high')),
        'tr_mode': _kept_choice(values, 'tr_mode'),
    }


def _kept_hook_class(building, cls: type) -> Tuple[type, Dict[str, Any]]:
    """The class of the hook whose arguments a model keeps, and those arguments
    (:func:`accim.sim.ems.hook_arguments.hook_arguments`), for the method ``from_model`` of a class.

    :param cls: The class asked: that of the model must be it, or a class of it.
    :raises ValueError: If the model keeps no arguments, or keeps those of another hook.
    """
    from accim.sim.ems.hook_arguments import PROGRAM, hook_arguments

    values = hook_arguments(building)
    if values is None:
        raise ValueError(f'The model keeps no arguments of a hook (the EMS program {PROGRAM}, which '
                         f'{", ".join(_KEPT_FUNCTIONS.values())} of accim 1.2.0 or later write): make the hook with '
                         f'its arguments, or prepare the model again.')
    kind = _KEPT_HOOKS.get(values.get('kind'))
    if kind is None or not issubclass(kind, cls):
        kept = f'kind {values.get("kind")!r}' if kind is None else f'those of {kind.__name__}'
        raise ValueError(f'The arguments of the hook that the model keeps (the EMS program {PROGRAM}) are {kept}, '
                         f'not those of {cls.__name__}.')
    return kind, values


def _kept_zones(building, sensor_prefix: str = 'SET_RH',
                functions: str = 'apply_set_setpoints, apply_sun2026_setpoints or apply_pmv_hook_setpoints'
                ) -> Dict[str, str]:
    """The zones of a model prepared for a hook (those of its ACCIS with the sensor of the relative humidity of the
    hook: ``SET_RH_<zone>`` for the hooks of the SET and of the PMV, ``ATHB_RH_<zone>`` for that of the ATHB), with the
    key of each one in the outputs of EnergyPlus (that of the sensor).

    :param sensor_prefix: The prefix of the sensor.
    :param functions: The functions that add it, for the message.
    :raises ValueError: If the model has none.
    """
    from accim.sim.ems.inputs import input_programs

    sensors = {str(s.Name).upper(): s for s in building.idfobjects['EnergyManagementSystem:Sensor']}
    keys: Dict[str, str] = {}
    for zone in input_programs(building):
        sensor = sensors.get(f'{sensor_prefix}_{zone}'.upper())
        if sensor is not None:
            keys[zone] = str(sensor.OutputVariable_or_OutputMeter_Index_Key_Name)
    if not keys:
        raise ValueError(f'The model has not the zones of the hook whose arguments it keeps (the programs '
                         f'SetInputData_<zone> of the ACCIS and the sensors {sensor_prefix}_<zone> of {functions}).')
    return keys


def _kept_hook_zones(building, kind: int) -> Dict[str, str]:
    """The zones of the hook of the kind that a model keeps (1, the SET; 2, comfort standard 24; 3, the ATHB; 4, the
    PMV), with the key of each one in the outputs of EnergyPlus (:func:`_kept_zones`, with the sensor of the relative
    humidity of the hook of the kind)."""
    if kind == 3:
        return _kept_zones(building, 'ATHB_RH', 'apply_athb_setpoints')
    return _kept_zones(building)


def _keep_arguments(building, hook, **others) -> None:
    """Write in a model the arguments of its hook (its method ``kept_arguments``) and others of the function that
    prepares it (those of the feedback of the EMS of the setpoints of the SET), as the lines of the EMS program that
    nothing runs (:mod:`accim.sim.ems.hook_arguments`)."""
    from accim.sim.ems.hook_arguments import set_hook_arguments

    set_hook_arguments(building, {**hook.kept_arguments(), **others})


def hook_from_model(building):
    """The hook of the setpoints of a model prepared by :func:`apply_set_setpoints`,
    :func:`apply_sun2026_setpoints`, :func:`apply_athb_setpoints` or :func:`apply_pmv_hook_setpoints`, made again from
    the arguments that the model keeps (since accim 1.2.0; the method ``from_model`` of its class): a
    :class:`SetSetpointHook`, a :class:`Sun2026SetpointHook` for comfort standard 24, an :class:`AthbSetpointHook` or a
    :class:`PmvSetpointHook`, as the function that prepared the model returned it, with the arguments that
    :func:`modify_set_setpoints`, :func:`modify_athb_setpoints` or :func:`modify_pmv_hook_setpoints` may have changed
    since. For the simulations of the model in another process or another day: ``run_ep(backend='api')`` and
    ``run_simulation(idf, epw, kept_hook=True)`` (:mod:`accim.sim.energyplus_api`) make it so for each model that they
    simulate, and check 4 of :func:`accim.utils.verification.verify_accim_simulation`, to calculate its setpoints
    again.

    :param building: The model (eppy); it is not changed.
    :return: The hook; None if the model keeps no arguments of a hook (the models without the setpoints of a hook,
        and those prepared by accim before 1.2.0, or by its first commits of the setpoints of the hooks of the ATHB and
        of the PMV, which did not keep them).
    :raises ValueError: If the arguments that the model keeps are not valid, or the model has not the zones of the hook
        or the People objects whose inputs it reads.
    """
    from accim.sim.ems.hook_arguments import hook_arguments

    values = hook_arguments(building)
    if values is None:
        return None
    # The class of the kind that the model keeps; that of the SET raises the error of a kind that is not known
    return _KEPT_HOOKS.get(values.get('kind'), SetSetpointHook).from_model(building)


def hook_from_file(path):
    """The hook of the setpoints of the model of an IDF file (:func:`hook_from_model` of the model, which eppy reads
    with the IDD of its EnergyPlus version, :func:`accim.sim.accis.load_idf`); None, without reading the model, if the
    file keeps no arguments of a hook (:func:`accim.sim.ems.hook_arguments.hook_arguments_of_file`).

    :param path: The path of the IDF file.
    """
    from accim.sim.accis import load_idf
    from accim.sim.ems.hook_arguments import hook_arguments_of_file

    if hook_arguments_of_file(path) is None:
        return None
    return hook_from_model(load_idf(path))


#: The inputs of the occupants that the hook of each kind reads from the People objects of its zones when the model
#: keeps no number of them: the hook of the ATHB (3) never reads the clothing insulation, which is a number or that of
#: its behavioural adaptation, and that of comfort standard 24 (2) keeps no number, so it reads the three
_PEOPLE_INPUTS_OF_KIND = {1: ('met', 'clo', 'air_speed'), 2: ('met', 'clo', 'air_speed'), 3: ('met', 'air_speed'),
                          4: ('met', 'clo', 'air_speed')}


def kept_people_inputs(building) -> Optional[List[str]]:
    """The inputs of the occupants that the hook of a model reads from the schedules of its People objects in each
    timestep: 'met' (their activity level schedule), 'clo' (their clothing insulation schedule, or the clothing
    insulation of the dynamic clothing model) and 'air_speed' (their air velocity schedule). They are those of which
    the model keeps no number among the arguments of its hook (:mod:`accim.sim.ems.hook_arguments`): the hook of the
    ATHB never reads the clothing insulation, and that of comfort standard 24 always reads the three. They are the
    inputs that the schedules of the People objects give to the setpoints, and so those that the parameters of the
    schedules of the People objects of the parametric module can change (``clothing_insulation``,
    ``activity_level_cooling_season``...).

    :param building: The model (eppy); it is not changed.
    :return: The inputs, in that order (an empty list if the hook reads none); None if the model keeps no arguments
        of a hook.
    """
    from accim.sim.ems.hook_arguments import hook_arguments

    values = hook_arguments(building)
    if values is None:
        return None
    return [name for name in _PEOPLE_INPUTS_OF_KIND.get(values.get('kind'), ()) if values.get(name) is None]


def update_people_sensors(building) -> Dict[str, dict]:
    """Make the sensors of the hook of a model read the schedules that its People objects have now.

    The functions that prepare a model for the setpoints of a hook (:func:`apply_set_setpoints`,
    :func:`apply_sun2026_setpoints`, :func:`apply_athb_setpoints` and :func:`apply_pmv_hook_setpoints`) add an EMS
    sensor for each input of the occupants that the hook reads from the People objects (:func:`kept_people_inputs`):
    that of the schedule that the People objects of each zone have then (or that of the clothing insulation that
    EnergyPlus calculates, with the dynamic clothing model of ASHRAE 55). If the People objects get other schedules
    afterwards (:func:`accim.sim.apmv.set_pmv_input_parameters` writes new ones) or another clothing insulation
    calculation method (:func:`accim.sim.people.set_clothing_method`), those sensors go on reading the old ones, and
    the setpoints of the hook would not follow the new inputs: call this function then.

    It removes the sensors of the inputs of the occupants of the zones of the hook and adds them again for the People
    objects as they are now, as the function that prepared the model would (with a thermal comfort model that reports
    the clothing insulation, if the dynamic clothing model needs one now). The outputs *Schedule Value* that the model
    requested of the schedules that the sensors read before (:func:`add_people_input_outputs`) are also requested of
    those that they read now, with the same frequencies; the old schedules, and the requests of their outputs, stay in
    the model. The modifiers of the parameters of the schedules of the People objects of the parametric module call it
    (:mod:`accim.parametric_and_optimisation.funcs_for_besos.param_apmv`).

    :param building: The model (eppy), changed in place.
    :return: The schedules of the People objects of each zone that the hook reads now (as :func:`people_inputs` gives
        them); empty, and nothing changes, if the model keeps no arguments of a hook or its hook reads no input from
        the People objects.
    :raises ValueError: Before changing anything, if the model has not the zones of the hook, or their People objects
        cannot give it its inputs: for instance, those of a zone have different schedules (those of a zone with
        several People objects after :func:`accim.sim.apmv.set_pmv_input_parameters`, which writes one schedule for
        each People object), or have not a schedule that the hook reads (or that the Pierce model needs, when they get
        it).
    """
    from accim.sim.ems.hook_arguments import hook_arguments

    needed = kept_people_inputs(building)
    if not needed:
        return {}
    # The zones and the People objects of the hook, as from_model reads them, without making the hook (whose table of
    # the setpoints of the SET would be calculated again)
    kind = hook_arguments(building)['kind']
    keys = _kept_hook_zones(building, kind)
    hook_name = 'the hook of the ATHB' if kind == 3 else (PmvSetpointHook if kind == 4 else SetSetpointHook)._hook_name
    people = _people_inputs(building, list(keys), needed, hook=hook_name)
    if 'clo' in needed and _needs_comfort_model(building, people):
        from accim.sim.people import add_thermal_comfort_model

        if kind != 4:
            # The schedules that the Pierce model needs, as apply_set_setpoints checks them
            people = _people_inputs(building, list(keys), needed, pierce=True, hook=hook_name)
        # It raises its errors before changing anything
        add_thermal_comfort_model(building, 'Fanger' if kind == 4 else 'Pierce')
    prefixes = _ATHB_PEOPLE_SENSORS if kind == 3 else _PEOPLE_SENSORS
    names = {f'{prefix}_{zone}'.upper() for prefix in prefixes.values() for zone in keys}
    old = [sensor for sensor in building.idfobjects['EnergyManagementSystem:Sensor']
           if str(sensor.Name).strip().upper() in names]
    # The schedule that each sensor read, by the name of the sensor
    before = {str(sensor.Name).strip().upper(): str(sensor.OutputVariable_or_OutputMeter_Index_Key_Name).strip()
              for sensor in old if str(sensor.OutputVariable_or_OutputMeter_Name).strip().upper() == 'SCHEDULE VALUE'}
    for sensor in old:
        building.removeidfobject(sensor)
    _add_people_sensors(building, people, needed, prefixes=prefixes)
    # The outputs of a schedule that a sensor read are also requested of the schedule that the sensor reads now
    requested: Dict[str, List[str]] = {}
    for output in building.idfobjects['Output:Variable']:
        if str(output.Variable_Name).strip().upper() == 'SCHEDULE VALUE':
            requested.setdefault(str(output.Key_Value).strip().upper(), []).append(str(output.Reporting_Frequency))
    for sensor in list(building.idfobjects['EnergyManagementSystem:Sensor']):
        schedule = str(sensor.OutputVariable_or_OutputMeter_Index_Key_Name).strip()
        previous = before.get(str(sensor.Name).strip().upper())
        if previous is not None and previous.upper() != schedule.upper() and previous.upper() in requested:
            _add_zone_output_variables(building, {schedule.upper(): schedule}, ['Schedule Value'],
                                       requested[previous.upper()])
    return {zone: dict(values, key=keys[zone]) for zone, values in people.items()}


def _kept_feedback(building, hook: SetSetpointHook, values: Mapping[str, Any]) -> None:
    """Write again the feedback of the EMS of a model of the setpoints of the SET (:mod:`accim.sim.ems.set_feedback`)
    with the range of a hook and the relaxation and the slope kept in the model: with comfort standard 24, with the
    setpoints of the SET and the band of its hook; with the setpoints of :func:`apply_set_setpoints`, with those that
    the model keeps (``values``: those of the hook are not them while :func:`modify_set_setpoints` changes them one at
    a time without its check), and without the outputs of the causal TSV. The feedback sets the outputs of the
    setpoints of the SET (:data:`SET_SETPOINT_OUTPUTS`, since 2026-12-23) in the models that have them: one prepared
    before keeps its programs without those lines."""
    from accim.sim.ems.set_feedback import PIERCE_SENSOR_PREFIX, feedback_zones, set_set_feedback_code
    from accim.sim.ems.setpoint_limits import _declared

    sensors = {str(s.Name).upper(): s for s in building.idfobjects['EnergyManagementSystem:Sensor']}
    occupants: Dict[str, str] = {}
    for zone in feedback_zones(building):
        sensor = sensors.get(f'{PIERCE_SENSOR_PREFIX}_{zone}'.upper())
        if sensor is None:
            raise ValueError(f'The model has not the sensor {PIERCE_SENSOR_PREFIX}_{zone} of the feedback of the EMS '
                             f'of the setpoints of the SET.')
        occupants[zone] = str(sensor.OutputVariable_or_OutputMeter_Index_Key_Name)
    if not occupants:
        raise ValueError('The model keeps the arguments of the feedback of the EMS of the setpoints of the SET, but '
                         'has not its programs (SetSETFeedback_<zone>).')
    if isinstance(hook, Sun2026SetpointHook):
        setpoints = (hook.set_heating_setpoint, hook.set_cooling_setpoint)
        causal = (hook.band, SUN2026_TSV_SLOPE, SUN2026_TSV_INTERCEPT)
    else:
        setpoints = (_kept_value(values, 'set_heating_setpoint'), _kept_value(values, 'set_cooling_setpoint'))
        causal = (None, None, None)
    prefixes = tuple(SET_SETPOINT_OUTPUTS.values())
    declared = _declared(building)
    reported = all(f'{prefix}_{zone}'.upper() in declared for zone in occupants for prefix in prefixes)
    set_set_feedback_code(building, occupants, setpoints[0], setpoints[1], causal[0],
                          _kept_value(values, 'ems_relaxation'), _kept_value(values, 'ems_slope'),
                          hook.temperature_range, causal[1], causal[2], activity_prefix=_PEOPLE_SENSORS['activity'],
                          setpoint_prefixes=prefixes if reported else None)


def _set_hook_standard_inputs(building, hook: 'Sun2026SetpointHook') -> None:
    """Keep the category and the comfort mode of the zones of comfort standard 24 of a model (the inputs CAT and
    ComfMod of their programs SetInputData_<zone>, in the output IDFs of :class:`accim.sim.accis.AddAccis` with it,
    since 2026-12-10) in step with those of its hook, which :func:`modify_set_setpoints` has changed: the EMS code of
    comfort standard 24 reads neither, but they say which setpoints the model has, as its file name does. The zones of
    another comfort standard (the models prepared with :func:`apply_sun2026_setpoints` after it) keep theirs."""
    from accim.sim.ems.inputs import input_programs, read_inputs, set_inputs

    values = {name: value for name, value in (('CAT', hook.category), ('ComfMod', hook.comfort_mode))
              if value is not None}
    for program in input_programs(building).values():
        if read_inputs(program).get('ComfStand') == hook.comfort_standard:
            set_inputs(program, values)


def _modified_occupants_input(values: Mapping[str, Any], name: str, value: Any) -> float:
    """The new number of an input of the occupants (``met``, ``clo`` or ``air_speed``) of the arguments that a model
    keeps, for the functions that change them.

    :param values: The arguments that the model keeps.
    :raises ValueError: If the model keeps no number of it (its hook reads it from the People objects), or the new
        value is not a number.
    """
    if values.get(name) is None or value is None:
        schedule = {'met': 'activity_level', 'clo': 'clothing_insulation', 'air_speed': 'air_velocity'}.get(name)
        raise ValueError(f'{name} can be changed to another number in the models that keep a number of it: '
                         f'whether the hook reads it from the People objects cannot be changed (their sensors '
                         f'are objects of the model). '
                         + (f'This model reads it from the schedules of its People objects, which {schedule} of '
                            f'accim.sim.apmv.set_pmv_input_parameters sets (with update_people_sensors after it; '
                            f'in the parametric module, the parameter {schedule}).'
                            if values.get(name) is None else 'Prepare the model again for that.'))
    return _check_number(name, value)


def _modified_range(value: Any, default: Tuple[float, float]) -> Tuple[Any, Any]:
    """The limits of a new ``temperature_range`` of the arguments that a model keeps: those given, or the default of
    the hook for None.

    :raises ValueError: If it is not (lower, higher).
    """
    try:
        low, high = default if value is None else value
    except (TypeError, ValueError):
        raise ValueError(f'temperature_range must be (lower, higher), not {value!r}.') from None
    return low, high


def modify_set_setpoints(building, check: bool = True, **arguments) -> None:
    """Change arguments of the setpoints of the SET of a model prepared by :func:`apply_set_setpoints` or
    :func:`apply_sun2026_setpoints`, in the arguments that the model keeps (since accim 1.2.0,
    :mod:`accim.sim.ems.hook_arguments`): the hooks made from the model afterwards (:func:`hook_from_model`,
    :func:`hook_from_file`) have them. It is to these setpoints what :func:`accim.sim.accis.modify_accis` is to the
    arguments of the ACCIS, and the modifiers of the parametric module call it
    (:mod:`accim.parametric_and_optimisation.funcs_for_besos.param_set`). A hook made before (that which the function
    that prepared the model returned) does not change: make it again.

    The arguments that can be changed are those that change no object of the model but the kept arguments:

    - with the setpoints of :func:`apply_set_setpoints`: ``set_cooling_setpoint``, ``set_heating_setpoint``; ``met``,
      ``clo`` and ``air_speed``, if the model keeps a number of them (those that the hook reads from the People objects
      are their schedules, and stay so); ``air_speed_heating`` (a number, or None for none), ``position`` ('sitting',
      'standing', or None for that of the metabolic rate), ``tolerance_k``, ``max_iterations`` and
      ``temperature_range`` ((low, high), or None for :data:`SET_TEMPERATURE_RANGE`). The setpoints of the SET can
      also be given by their midpoint and the width of their band, ``set_midpoint`` (°C of SET) and ``set_band`` (K of
      SET, greater than 0): the heating setpoint is then ``set_midpoint - set_band/2`` and the cooling one
      ``set_midpoint + set_band/2``, which cannot cross each other whatever the two numbers are (for the samplings and
      the optimisations of the parametric module, whose parameters change one at a time). The model keeps both numbers
      beside the setpoints: the one that is not given is the one that it keeps, or that of its setpoints (their
      midpoint, or their difference) if it keeps none, so the setpoints are the same in whichever order both are
      changed; changing ``set_cooling_setpoint`` or ``set_heating_setpoint`` afterwards removes them. They cannot be
      given together with the setpoints. In the models with the fallback of the EMS (``ems_fallback=True``, since
      2026-12-10), also ``ems_relaxation`` and ``ems_slope`` (None for their defaults), and not
      ``air_speed_heating``;
    - with comfort standard 24 (:func:`apply_sun2026_setpoints`): ``comfort_mode``, ``category``, ``tsv_limit`` (None
      for that of the paper) and ``set_offset`` (None for none, with comfort mode 1), ``air_speed_heating`` (not with
      the fallback of the EMS), ``position``, ``tolerance_k``, ``max_iterations`` and ``temperature_range``; and, in
      the models with the fallback of the EMS (``ems_fallback=True``), ``ems_relaxation`` and ``ems_slope`` (None for
      their defaults).

    In the models with the fallback of the EMS, of either function, the programs of the feedback
    (``SetSETFeedback_<zone>``) are written again with the new setpoints of the SET, band, range, relaxation and
    slope, so the model simulated with EnergyPlus alone has them too. In the output IDFs of comfort standard 24 of
    :class:`accim.sim.accis.AddAccis` (since 2026-12-10), whose zones have that comfort standard, the category and the
    comfort mode of the zones (the inputs CAT and ComfMod of their programs SetInputData_<zone>) follow those of the
    hook: :func:`accim.sim.accis.modify_accis` does not change them in those zones.

    ``method``, ``tr_mode``, ``ems_fallback`` and whether the hook reads ``met``, ``clo`` and ``air_speed`` from the
    People objects cannot be changed: they change the sensors, outputs and programs of the model (prepare the model
    again with them).

    :param building: The model (eppy), changed in place.
    :param check: True (the default) to check that the heating setpoint of the SET is lower than the cooling one; False
        to leave that check for when the hook is made (:meth:`SetSetpointHook.from_model` raises it), for the changes
        made one argument at a time, as those of the parameters of a parametric simulation, whose values can cross
        each other on the way (the other checks are always made).
    :param arguments: The arguments to change, with their new values.
    :raises ValueError: If the model keeps no arguments of the setpoints of the SET (those of the hooks of the ATHB
        and of the PMV are changed by :func:`modify_athb_setpoints` and :func:`modify_pmv_hook_setpoints`), an argument
        cannot be changed, or the arguments are not valid together; nothing is changed then.
    """
    from accim.sim.ems.hook_arguments import PROGRAM, hook_arguments, program_lines, set_hook_arguments
    from accim.sim.ems.mixed_mode_control import check_no_changeover
    from accim.sim.ems.set_feedback import DEFAULT_RELAXATION, DEFAULT_SLOPE

    check_no_changeover(building)
    values = hook_arguments(building)
    kind = None if values is None else _KEPT_HOOKS.get(values.get('kind'))
    if kind is None or kind.kept_kind not in (SetSetpointHook.kept_kind, Sun2026SetpointHook.kept_kind):
        # The models of the hooks of the ATHB and of the PMV keep their own arguments, with their own functions
        other = '' if kind is None else (f' It keeps those of {kind.__name__}, which '
                                         f'{_MODIFY_FUNCTIONS[kind.kept_kind]} changes.')
        raise ValueError(f'The model keeps no arguments of the setpoints of the SET (the EMS program {PROGRAM}): '
                         f'prepare it with apply_set_setpoints or apply_sun2026_setpoints (accim 1.2.0 or later).'
                         + other)
    allowed = _MODIFIED_ARGUMENTS[kind.kept_kind]
    unknown = [name for name in arguments if name not in allowed]
    if unknown:
        raise ValueError(f'modify_set_setpoints cannot change {", ".join(unknown)} in a model with the setpoints of '
                         f'{kind.__name__}: it changes {", ".join(allowed)} (the others change objects of the model: '
                         f'prepare it again with them).')
    fallback = bool(values.get('ems_fallback'))
    new = dict(values)
    by_midpoint = [name for name in _SET_MIDPOINT_AND_BAND if name in arguments]
    by_setpoints = [name for name in _SET_PAIR if name in arguments]
    if by_midpoint and by_setpoints:
        raise ValueError(f'The setpoints of the SET are changed by themselves ({" and ".join(_SET_PAIR)}) or by their '
                         f'midpoint and the width of their band ({" and ".join(_SET_MIDPOINT_AND_BAND)}), not by both '
                         f'({", ".join(by_setpoints + by_midpoint)}).')
    if by_setpoints:
        # The midpoint and the band that the model may keep are no longer those of its setpoints
        for name in _SET_MIDPOINT_AND_BAND:
            new.pop(name, None)
    if by_midpoint:
        heating, cooling = (_kept_value(values, name) for name in _SET_PAIR)
        derived = {'set_midpoint': (heating + cooling) / 2, 'set_band': cooling - heating}
        midpoint, band = (_check_number(name, arguments[name]) if name in arguments
                          else values.get(name, derived[name]) for name in _SET_MIDPOINT_AND_BAND)
        if not midpoint - band / 2 < midpoint + band / 2:
            raise ValueError(f'set_band, the width of the band of the setpoints of the SET (K), must be greater than 0, '
                             f'not {band!r}' + ('.' if not band > 0 else f' (with a midpoint of {midpoint!r}, both '
                                                                         f'setpoints would be the same number).'))
        new.update(set_midpoint=midpoint, set_band=band, set_heating_setpoint=midpoint - band / 2,
                   set_cooling_setpoint=midpoint + band / 2)
    for name, value in arguments.items():
        if name in _SET_MIDPOINT_AND_BAND:
            continue
        if name in ('met', 'clo', 'air_speed'):
            new[name] = _modified_occupants_input(values, name, value)
        elif name in ('ems_relaxation', 'ems_slope'):
            if not fallback:
                raise ValueError(f'{name} is an argument of the fallback of the EMS, which this model has not '
                                 f'(apply_set_setpoints or apply_sun2026_setpoints with ems_fallback=True).')
            default = DEFAULT_RELAXATION if name == 'ems_relaxation' else DEFAULT_SLOPE
            new[name] = default if value is None else _check_number(name, value)
        elif name == 'temperature_range':
            new['temperature_low'], new['temperature_high'] = _modified_range(value, SET_TEMPERATURE_RANGE)
        elif name == 'position':
            if value is not None and value not in _KEPT_CODES['position']:
                raise ValueError(f"position must be 'standing', 'sitting' or None, not {value!r}.")
            new[name] = _KEPT_CODES['position'].get(value)
        elif name == 'comfort_mode':
            new[name] = _sun2026_comfort_mode(value)
        else:
            if name == 'air_speed_heating' and fallback and value is not None:
                raise ValueError('The fallback of the EMS of this model takes the air velocity schedule of the People '
                                 'objects in both setpoints: it cannot take air_speed_heating.')
            new[name] = value
    new = {name: value for name, value in new.items() if value is not None}
    # The checks of the class of the hook, with a hook of one zone by bisection, which calculates nothing
    trial = dict(kind._kept_to_arguments(new))
    if kind.kept_kind == 1:
        trial['method'] = 'bisection'
        heating = _check_number('set_heating_setpoint', trial['set_heating_setpoint'])
        cooling = _check_number('set_cooling_setpoint', trial['set_cooling_setpoint'])
        if not check and not heating < cooling:
            # The setpoints of the SET can cross each other while they are changed one at a time
            trial.update(set_heating_setpoint=cooling - 1.0)
    hook = kind(['zone'], **trial)
    if kind.kept_kind == 2:
        # As apply_sun2026_setpoints keeps it: the half-width of the band of TSV of the hook (0.5 for None)
        new['tsv_limit'] = hook.tsv_limit
    # The errors of the lines of the kept arguments too, before anything is changed
    program_lines(new)
    if fallback:
        if not 0 < _kept_value(new, 'ems_relaxation') <= 1:
            raise ValueError(f"ems_relaxation must be greater than 0 and not greater than 1, not "
                             f"{new['ems_relaxation']!r}.")
        if _kept_value(new, 'ems_slope') <= 0:
            raise ValueError(f"ems_slope must be greater than 0, not {new['ems_slope']!r}.")
        _kept_feedback(building, hook, new)
    set_hook_arguments(building, new)
    if kind.kept_kind == Sun2026SetpointHook.kept_kind:
        # The zones of comfort standard 24 of the output IDFs of AddAccis say the category and the comfort mode too
        _set_hook_standard_inputs(building, hook)


def _modify_pmv_setpoints(building, kept_kind: int, check: bool, arguments: Mapping[str, Any]) -> None:
    """Change arguments of the setpoints of the hook of the ATHB (kind 3) or of the PMV (kind 4) in those that a model
    keeps: :func:`modify_athb_setpoints` and :func:`modify_pmv_hook_setpoints`, which are to these setpoints what
    :func:`modify_set_setpoints` is to those of the SET.

    :param kept_kind: The kind of the hook whose arguments the model must keep (:attr:`SetSetpointHook.kept_kind`).
    :param check: False to leave the check of the heating setpoint against the cooling one for when the hook is made.
    :param arguments: The arguments to change, with their new values.
    :raises ValueError: If the model keeps no arguments of that hook, an argument cannot be changed, or the arguments
        are not valid together (or the model has the changeover of a development version of accim); nothing is changed
        then.
    """
    from accim.sim.ems.hook_arguments import PROGRAM, hook_arguments, program_lines, set_hook_arguments
    from accim.sim.ems.mixed_mode_control import check_no_changeover

    check_no_changeover(building)
    kind, function = _KEPT_HOOKS[kept_kind], _MODIFY_FUNCTIONS[kept_kind]
    values = hook_arguments(building)
    if values is None or values.get('kind') != kept_kind:
        kept = None if values is None else _KEPT_HOOKS.get(values.get('kind'))
        other = '' if kept is None else (f' It keeps those of {kept.__name__}, which '
                                         f'{_MODIFY_FUNCTIONS[kept.kept_kind]} changes.')
        raise ValueError(f'The model keeps no arguments of the setpoints of {_PMV_PAIR_NAMES[kept_kind]} (the EMS '
                         f'program {PROGRAM}): prepare it with {_KEPT_FUNCTIONS[kept_kind]} (accim 1.2.0 or later).'
                         + other)
    allowed = _MODIFIED_ARGUMENTS[kept_kind]
    unknown = [name for name in arguments if name not in allowed]
    if unknown:
        raise ValueError(f'{function} cannot change {", ".join(unknown)} in a model with the setpoints of '
                         f'{kind.__name__}: it changes {", ".join(allowed)} (the others change objects of the model: '
                         f'prepare it again with them).')
    default_range = ATHB_TEMPERATURE_RANGE if kept_kind == AthbSetpointHook.kept_kind else PMV_HOOK_TEMPERATURE_RANGE
    new = dict(values)
    for name, value in arguments.items():
        if name == 'clo' and kept_kind == AthbSetpointHook.kept_kind:
            # That of the ATHB is not read from the People objects: 'adaptive' (no line of it is kept), or a number
            if value is None or (isinstance(value, str) and value != 'adaptive'):
                raise ValueError(f"clo must be 'adaptive' (the clothing insulation of the behavioural adaptation of "
                                 f"the ATHB) or a clothing insulation (clo), not {value!r}.")
            new[name] = None if isinstance(value, str) else _check_number(name, value, 0.0)
        elif name in ('met', 'clo', 'air_speed'):
            new[name] = _modified_occupants_input(values, name, value)
        elif name == 'temperature_range':
            new['temperature_low'], new['temperature_high'] = _modified_range(value, default_range)
        elif name == 'relative_air_speed':
            if not isinstance(value, bool):
                raise ValueError(f'relative_air_speed must be True or False, not {value!r}.')
            new[name] = 1 if value else 0
        else:
            new[name] = value
    new = {name: value for name, value in new.items() if value is not None}
    # The checks of the class of the hook, with a hook of one zone, which calculates nothing
    trial = dict(kind._kept_to_arguments(new))
    heating_name, cooling_name = _PMV_PAIRS[kept_kind]
    heating = _check_number(heating_name, trial[heating_name])
    cooling = _check_number(cooling_name, trial[cooling_name])
    if not check and not heating < cooling:
        # The setpoints can cross each other while they are changed one at a time
        trial[heating_name] = cooling - 1.0
    kind(['zone'], **trial)
    # The errors of the lines of the kept arguments too, before anything is changed
    program_lines(new)
    set_hook_arguments(building, new)


def modify_athb_setpoints(building, check: bool = True, **arguments) -> None:
    """Change arguments of the setpoints of the ATHB of a model prepared by :func:`apply_athb_setpoints`, in the
    arguments that the model keeps (since accim 1.2.0, :mod:`accim.sim.ems.hook_arguments`): the hooks made from the
    model afterwards (:func:`hook_from_model`, :func:`hook_from_file`) have them. It is to these setpoints what
    :func:`modify_set_setpoints` is to those of the SET, and the modifiers of the parametric module call it
    (:mod:`accim.parametric_and_optimisation.funcs_for_besos.param_hooks`). A hook made before (that which
    :func:`apply_athb_setpoints` returned) does not change: make it again.

    The arguments that can be changed are those that change no object of the model but the kept arguments:
    ``athb_cooling_setpoint`` and ``athb_heating_setpoint``; ``met`` and ``air_speed``, if the model keeps a number of
    them (those that the hook reads from the People objects are their schedules, and stay so); ``clo`` ('adaptive' for
    the clothing insulation of the behavioural adaptation, or a clothing insulation), ``tolerance_k``,
    ``max_iterations`` and ``temperature_range`` ((low, high), or None for :data:`ATHB_TEMPERATURE_RANGE`).

    :param building: The model (eppy), changed in place.
    :param check: True (the default) to check that the heating setpoint of the ATHB is lower than the cooling one;
        False to leave that check for when the hook is made (:meth:`AthbSetpointHook.from_model` raises it), for the
        changes made one argument at a time, as those of the parameters of a parametric simulation, whose values can
        cross each other on the way (the other checks are always made).
    :param arguments: The arguments to change, with their new values.
    :raises ValueError: If the model keeps no arguments of the setpoints of the ATHB, an argument cannot be changed, or
        the arguments are not valid together; nothing is changed then.
    """
    _modify_pmv_setpoints(building, 3, check, arguments)


def modify_pmv_hook_setpoints(building, check: bool = True, **arguments) -> None:
    """Change arguments of the setpoints of the PMV of a model prepared by :func:`apply_pmv_hook_setpoints`, in the
    arguments that the model keeps (since accim 1.2.0, :mod:`accim.sim.ems.hook_arguments`): the hooks made from the
    model afterwards (:func:`hook_from_model`, :func:`hook_from_file`) have them, as :func:`modify_athb_setpoints`
    does for the setpoints of the ATHB, and the modifiers of the parametric module call it
    (:mod:`accim.parametric_and_optimisation.funcs_for_besos.param_hooks`). The Fanger thermostats of
    :func:`accim.sim.apmv.apply_pmv_setpoints` are not those of a hook, and their models keep no such arguments.

    The arguments that can be changed are those that change no object of the model but the kept arguments:
    ``pmv_cooling_setpoint`` and ``pmv_heating_setpoint``; ``met``, ``clo`` and ``air_speed``, if the model keeps a
    number of them (those that the hook reads from the People objects are their schedules, and stay so);
    ``relative_air_speed`` (True or False), ``tolerance_k``, ``max_iterations`` and ``temperature_range`` ((low,
    high), or None for :data:`PMV_HOOK_TEMPERATURE_RANGE`). ``tr_mode`` cannot be changed, as in
    :func:`modify_set_setpoints`.

    :param building: The model (eppy), changed in place.
    :param check: True (the default) to check that the heating setpoint of the PMV is lower than the cooling one;
        False to leave that check for when the hook is made (:meth:`SetSetpointHook.from_model` raises it), as in
        :func:`modify_athb_setpoints`.
    :param arguments: The arguments to change, with their new values.
    :raises ValueError: If the model keeps no arguments of the setpoints of the PMV of the hook, an argument cannot be
        changed, or the arguments are not valid together; nothing is changed then.
    """
    _modify_pmv_setpoints(building, 4, check, arguments)


# The PMV of Fanger as temperature setpoints (decision of the author of 2026-11-24) ---------------------------------

def fanger_pmv(air_temperature, mean_radiant_temperature, air_speed, relative_humidity, met, clo):
    """The predicted mean vote (PMV) of Fanger of pythermalcomfort (``pythermalcomfort.models.pmv_ppd_iso``, 4.8.1,
    with its default model, ISO 7730:2025), without external work, without the limits of its inputs
    (``limit_inputs=False``) and without rounding.

    :param air_temperature: The air temperature (°C), a number or an array.
    :param mean_radiant_temperature: The mean radiant temperature (°C).
    :param air_speed: The relative air speed (m/s; :func:`relative_air_speed`).
    :param relative_humidity: The relative humidity (%).
    :param met: The metabolic rate (met).
    :param clo: The clothing insulation (clo).
    :return: The PMV (a number, or an array for arrays).
    :raises ImportError: If pythermalcomfort is not installed.
    """
    try:
        from pythermalcomfort.models import pmv_ppd_iso
    except ImportError as error:
        raise ImportError('The setpoints of the PMV of the hook need pythermalcomfort (4.8 or later, Python 3.11 or '
                          'later): install it with pip install accim[comfort] (or pip install '
                          'pythermalcomfort).') from error
    result = pmv_ppd_iso(tdb=air_temperature, tr=mean_radiant_temperature, vr=air_speed, rh=relative_humidity,
                         met=met, clo=clo, wme=0, limit_inputs=False, round_output=False).pmv
    try:
        return float(result)
    except TypeError:
        return result


class PmvSetpointHook(SetSetpointHook):
    """The hook of the backend of the Python API of EnergyPlus that sets the setpoints of the operative temperature of
    the predicted mean vote (PMV) of Fanger in the zones of a model with the ACCIS; :func:`apply_pmv_hook_setpoints`
    prepares the model and returns it (decision of the author of 2026-11-24, ``notes/decisions.md``: the PMV setpoints
    of the validation study of block F in mixed mode, in which the windows follow the setpoints of the ACCIS; the
    Fanger thermostats of :func:`accim.sim.apmv.apply_pmv_setpoints`, whose models have no ACCIS, stay as the
    alternative).

    It is a hook by bisection as that of the SET (:class:`SetSetpointHook` with ``method='bisection'``, whose sensors
    it shares: ``SET_MAT_<zone>``, ``SET_MRT_<zone>``, ``SET_RH_<zone>`` and those of the People objects), with the PMV
    of pythermalcomfort instead of the SET (:func:`fanger_pmv`, with the relative air speed of the air speed and the
    metabolic rate, :func:`relative_air_speed`): at the beginning of each timestep before the EMS programs, it finds
    the temperatures whose PMV is ``pmv_heating_setpoint`` and ``pmv_cooling_setpoint`` (-0.5 and 0.5 by default,
    category II of EN 16798-1 and B of ISO 7730) and gives them to the ACCIS as the limits of the comfort band
    (:mod:`accim.sim.ems.hook_setpoints`), with the metabolic rate, the clothing insulation and the air speed of the
    People object of each zone in the timestep (None, the default) or those given, the relative humidity of the zone
    and, with ``tr_mode='zone'`` (the default), its mean radiant temperature (the unknown of the bisection is then the
    air temperature, and the setpoints are the operative temperatures (air + mean radiant temperature)/2, as in the
    hook of the SET). It reports the PMV of each zone with those inputs (``HookPMV_<zone>``, averaged) and the hours in
    which a setpoint is at a limit of ``temperature_range`` (``HookPMVsaturated_<zone>``, summed), of which it warns at
    the end of the simulation. It has neither the table of the hook of the SET nor ``air_speed_heating``.

    :param zones: The zones, by their names in the EMS objects.
    :param pmv_cooling_setpoint: The cooling setpoint of the PMV.
    :param pmv_heating_setpoint: The heating setpoint of the PMV, lower than the cooling one.
    :param met: The metabolic rate (met), or None (the default) for that of the People object of each zone in each
        timestep; and so ``clo`` (clo) and ``air_speed`` (m/s, that of the zone: the hook adds the air speed of the
        activity). Out of the ranges within which ISO 7730:2025 uses the PMV, it warns.
    :param tolerance_k: The largest width of the interval of the bisection (K).
    :param max_iterations: The largest number of iterations of the bisection.
    :param temperature_range: The range of the setpoints of the operative temperature (°C); None for
        :data:`PMV_HOOK_TEMPERATURE_RANGE`. The setpoints out of it are its limits.
    :param tr_mode: 'zone' (the default) or 'equal_air' (:data:`TR_MODES`).
    :param clothing_sources: As in :class:`SetSetpointHook`.
    :param relative_air_speed: True (the default) for the relative air speed of ISO 7730 and ASHRAE 55, the air speed
        plus 0.3·(met − 1) above 1 met (:func:`relative_air_speed`), as the hook of the ATHB; False for the air speed
        itself, as the Fanger model of EnergyPlus takes the air velocity schedule of the People objects. In a week of
        January and a week of July of an office in Seville (1.06 met, 0.137 m/s, 1.0 and 0.5 clo; EnergyPlus 25.1,
        measured on 2026-11-24, ``notes/decisions.md``), the PMV of the Fanger model of EnergyPlus was 0.04 and 0.05
        above that of pythermalcomfort with the same air speed, and 0.07 and 0.11 above it with the relative one.
    :raises ImportError: If pythermalcomfort is not installed (when the PMV is first calculated).
    """

    _index_output = 'HookPMV'
    _saturated_output = 'HookPMVsaturated'
    #: Its models have no outputs of the setpoints of its index, nor of its inputs (those of the SET are of its hooks
    #: only)
    _setpoint_variables = None
    _reports_inputs = False
    #: The kind of the hook in the arguments that its model keeps (:attr:`SetSetpointHook.kept_kind`)
    kept_kind = 4
    _hook_name = 'the hook of the PMV'

    def __init__(self, zones: Sequence[str], pmv_cooling_setpoint: float = 0.5, pmv_heating_setpoint: float = -0.5,
                 met: Optional[float] = None, clo: Optional[float] = None, air_speed: Optional[float] = None,
                 tolerance_k: float = 0.05, max_iterations: int = 20,
                 temperature_range: Optional[Tuple[float, float]] = None, tr_mode: str = 'zone',
                 clothing_sources: Optional[Dict[str, str]] = None, relative_air_speed: bool = True):
        if not isinstance(relative_air_speed, bool):
            raise ValueError(f'relative_air_speed must be True or False, not {relative_air_speed!r}.')
        cooling = _check_number('pmv_cooling_setpoint', pmv_cooling_setpoint)
        heating = _check_number('pmv_heating_setpoint', pmv_heating_setpoint)
        if not heating < cooling:
            raise ValueError(f'pmv_heating_setpoint ({pmv_heating_setpoint}) must be lower than pmv_cooling_setpoint '
                             f'({pmv_cooling_setpoint}).')
        with warnings.catch_warnings():
            # The warnings of the ranges of the inputs of the SET, which are not those of the PMV
            warnings.simplefilter('ignore', UserWarning)
            super().__init__(zones, cooling, heating, met=met, clo=clo, air_speed=air_speed, position='sitting',
                             tolerance_k=tolerance_k, max_iterations=max_iterations,
                             temperature_range=(PMV_HOOK_TEMPERATURE_RANGE if temperature_range is None
                                                else temperature_range),
                             method='bisection', tr_mode=tr_mode, clothing_sources=clothing_sources)
        self.pmv_cooling_setpoint = cooling
        self.pmv_heating_setpoint = heating
        self.relative_air_speed = relative_air_speed
        _warn_pmv_ranges(self.met, self.air_speed)

    def __repr__(self) -> str:
        return (f'PmvSetpointHook(zones={self.zones!r}, pmv_cooling_setpoint={self.pmv_cooling_setpoint}, '
                f'pmv_heating_setpoint={self.pmv_heating_setpoint}, met={self.met}, clo={self.clo}, '
                f'air_speed={self.air_speed}, tr_mode={self.tr_mode!r}, '
                f'relative_air_speed={self.relative_air_speed})')

    def kept_arguments(self) -> Dict[str, Any]:
        """The arguments of the hook as its model keeps them (see :meth:`SetSetpointHook.kept_arguments`): with the
        setpoints of the PMV instead of those of the SET, with ``relative_air_speed`` as 1 or 0, and without the
        arguments that this hook has not (``air_speed_heating``, the posture and the method, the bisection)."""
        values = super().kept_arguments()
        for name in ('set_cooling_setpoint', 'set_heating_setpoint', 'air_speed_heating', 'position', 'method'):
            del values[name]
        # The setpoints after the kind, as the hooks of the SET keep theirs
        return {'kind': values.pop('kind'), 'pmv_cooling_setpoint': self.pmv_cooling_setpoint,
                'pmv_heating_setpoint': self.pmv_heating_setpoint, **values,
                'relative_air_speed': 1 if self.relative_air_speed else 0}

    @classmethod
    def _kept_to_arguments(cls, values: Mapping[str, Any]) -> Dict[str, Any]:
        relative = _kept_value(values, 'relative_air_speed')
        if relative not in (0, 1):
            raise ValueError(f'The relative_air_speed that the model keeps is {relative!r}, not 1 (True) or 0 (False).')
        return {
            'pmv_cooling_setpoint': _kept_value(values, 'pmv_cooling_setpoint'),
            'pmv_heating_setpoint': _kept_value(values, 'pmv_heating_setpoint'),
            'met': values.get('met'),
            'clo': values.get('clo'),
            'air_speed': values.get('air_speed'),
            'tolerance_k': _kept_value(values, 'tolerance_k'),
            'max_iterations': _kept_iterations(values),
            'temperature_range': (_kept_value(values, 'temperature_low'), _kept_value(values, 'temperature_high')),
            'tr_mode': _kept_choice(values, 'tr_mode'),
            'relative_air_speed': bool(relative),
        }

    def _index(self, air_temperature, mean_radiant_temperature, air_speed, relative_humidity, met, clo, position):
        """The PMV, with the relative air speed of the air speed of the zone and the metabolic rate (with the air
        speed itself, with ``relative_air_speed=False``)."""
        if self.relative_air_speed:
            air_speed = relative_air_speed(air_speed, met)
        return fanger_pmv(air_temperature, mean_radiant_temperature, air_speed, relative_humidity, met, clo)

    def prepare(self) -> None:
        """Calculate the PMV with numbers and with arrays of two values (the calls of the bisection), which
        :func:`accim.sim.energyplus_api.run_simulation` does in the process of the simulation before it loads the
        library of the API of EnergyPlus, as the hook of the SET (pythermalcomfort compiles the PMV with numba too);
        the inputs that the hook reads from the People objects are 1.1 met, 0.5 clo and 0.1 m/s in these calls. It
        also resets :attr:`saturated_hours`."""
        import numpy as np

        self.saturated_hours = {}
        met = 1.1 if self.met is None else self.met
        clo = 0.5 if self.clo is None else self.clo
        air_speed = 0.1 if self.air_speed is None else self.air_speed
        temperatures = np.array([24.0, 26.0])
        self._index(25.0, 25.0, air_speed, 50.0, met, clo, None)
        self._index(temperatures, temperatures, air_speed, 50.0, met, clo, None)
        self._index(temperatures, 25.0, air_speed, 50.0, met, clo, None)

    def zone_pmv(self, air_temperature, mean_radiant_temperature, relative_humidity, met: Optional[float] = None,
                 clo: Optional[float] = None, air_speed: Optional[float] = None):
        """The PMV of a zone with the metabolic rate, clothing insulation and air speed of the hook, or those given
        (:func:`fanger_pmv` with the relative air speed); numbers, or arrays of the temperatures and humidity."""
        met, clo, air_speed = self._inputs(met, clo, air_speed)
        return self._index(air_temperature, mean_radiant_temperature, air_speed, relative_humidity, met, clo, None)

    #: The index of the zone that the hook reports (the method of the hook of the SET): its PMV
    zone_set = zone_pmv

    def finish(self) -> None:
        """Warn of the hours in which a setpoint was at a limit of ``temperature_range``, if any, after a simulation
        (:func:`accim.sim.energyplus_api.run_simulation` calls it)."""
        hours = {zone: value for zone, value in self.saturated_hours.items() if value > 0}
        if hours:
            warnings.warn(f'The setpoints of the PMV were at a limit of temperature_range {self.temperature_range} °C '
                          f'(the PMV of the setpoint is out of it) in '
                          + ', '.join(f'{zone}: {value:.2f} h' for zone, value in hours.items())
                          + ' (the outputs HookPMVsaturated_<zone>): widen temperature_range, or check the setpoints '
                            'of the PMV, the inputs of the occupants and the mean radiant temperature of the zones.',
                          UserWarning, stacklevel=2)


_KEPT_HOOKS[PmvSetpointHook.kept_kind] = PmvSetpointHook


def pmv_hook_zone_outputs(zone: str) -> List[str]:
    """The names of the outputs of the hook of the PMV of a zone (:func:`apply_pmv_hook_setpoints`): its PMV and its
    hours with a setpoint at a limit of the range of the bisection."""
    return [f'{prefix}_{zone}' for prefix in (*_PMV_HOOK_OUTPUTS, *_PMV_HOOK_SUMMED_OUTPUTS)]


def apply_pmv_hook_setpoints(building, pmv_cooling_setpoint: float = 0.5, pmv_heating_setpoint: float = -0.5,
                             met: Optional[float] = None, clo: Optional[float] = None,
                             air_speed: Optional[float] = None, tr_mode: str = 'zone', tolerance_k: float = 0.05,
                             max_iterations: int = 20, temperature_range: Optional[Tuple[float, float]] = None,
                             output_frequencies: Optional[Sequence[str]] = None,
                             relative_air_speed: bool = True) -> PmvSetpointHook:
    """Prepare a model with the ACCIS (temperature setpoints, with full air-conditioning or in mixed mode, as
    :func:`apply_set_setpoints`) for the setpoints of the PMV of Fanger as setpoints of the operative temperature, and
    return the hook that sets them (:class:`PmvSetpointHook`).

    Its zones get the EMS sensors of the hooks of the SET (``SET_MAT_<zone>``, ``SET_MRT_<zone>`` and
    ``SET_RH_<zone>``, and those of the schedules of their People objects that the hook reads), the outputs of
    EnergyPlus of those variables, the global variables and outputs ``HookPMV_<zone>`` (averaged) and
    ``HookPMVsaturated_<zone>`` (summed), and the program ``ApplyHookSetpoints_<zone>`` with which the hook gives its
    setpoints to the ACCIS (:mod:`accim.sim.ems.hook_setpoints`; in mixed mode, also ``ApplyHookVST_<zone>``). With
    the clothing insulation of the dynamic clothing model in a zone, the People objects get the Fanger model unless
    they all have the Fanger, Pierce or KSU model, as in :func:`apply_set_setpoints` with the Pierce model. The model
    also keeps the arguments of the hook (since accim 1.2.0: the EMS program ``HookArguments``, which nothing runs,
    :mod:`accim.sim.ems.hook_arguments`), with which :func:`hook_from_model` and :func:`hook_from_file` make the hook
    again and which :func:`modify_pmv_hook_setpoints` changes. The model
    must be simulated with the backend of the Python API and the hook (``run_ep(backend='api')``, which makes the hook
    of each model from the arguments that it keeps; or ``run_ep(backend='api', hooks=[hook])``):
    without it, its setpoints are those of the ACCIS (and ``HookPMV_<zone>`` is 0). Unlike the Fanger thermostats of
    :func:`accim.sim.apmv.apply_pmv_setpoints`, which control the PMV that EnergyPlus calculates, the setpoints are
    temperatures: everything that the ACCIS does with its setpoints (the tolerance, the minimum and maximum, the hour
    counters, the windows of mixed mode and the outputs) follows them.

    :param building: The model (eppy), changed in place.
    :param output_frequencies: The reporting frequencies of the outputs ('timestep', 'hourly'...); None (the default)
        for those of the EMS outputs of the model (those of the ACCIS), or hourly if it has none.
    :return: The hook, with the other arguments (see :class:`PmvSetpointHook`), and the keys of the zones in the
        outputs (``hook.keys``).
    :raises ValueError: If the model has no ACCIS of accim 1.0.0 or later, has already the objects of the SET or of
        the ATHB (they would set the same thermostats), has not the People objects whose inputs the hook reads, or has
        EMS objects of its own whose names it cannot share with those of the hook (:mod:`accim.sim.ems.own_names`,
        since 2026-12-29); or if an argument is not valid.
    """
    call = dict(locals())
    keys = _model_zones(building, 'the PMV of the hook', _HOOK_SENSOR_PREFIXES, running_mean=False)
    needed = [name for name, value in (('met', met), ('clo', clo), ('air_speed', air_speed)) if value is None]
    people = _people_inputs(building, list(keys), needed, hook='the hook of the PMV') if needed else {}
    hook = PmvSetpointHook(list(keys), pmv_cooling_setpoint=pmv_cooling_setpoint,
                           pmv_heating_setpoint=pmv_heating_setpoint, met=met, clo=clo, air_speed=air_speed,
                           tolerance_k=tolerance_k, max_iterations=max_iterations,
                           temperature_range=temperature_range, tr_mode=tr_mode,
                           clothing_sources={zone: values['clothing_source'] for zone, values in people.items()},
                           relative_air_speed=relative_air_speed)
    hook.keys = dict(keys)
    hook.people = {zone: dict(values, key=keys[zone]) for zone, values in people.items()}
    check_own_ems_names(building, lambda model: apply_pmv_hook_setpoints(**{**call, 'building': model}))
    if 'clo' in needed and _needs_comfort_model(building, people):
        from accim.sim.people import add_thermal_comfort_model

        # It raises its errors before changing anything
        add_thermal_comfort_model(building, 'Fanger')
    frequencies = _output_frequencies(building, output_frequencies)
    _add_hook_objects(building, keys, _SET_SENSORS, _PMV_HOOK_OUTPUTS, frequencies, summed=_PMV_HOOK_SUMMED_OUTPUTS)
    _add_people_sensors(building, people, needed)
    _add_zone_output_variables(building, keys, _SET_ZONE_VARIABLES, frequencies)
    # The model keeps the arguments of its hook, with which it can be made again (hook_from_model)
    _keep_arguments(building, hook)
    return hook


def _results_column(results, key: str, variable: str, frequency: Optional[str]):
    """The column of an output of EnergyPlus of a key in the results of a simulation (its CSV file), or None."""
    start = f'{key}:{variable} ['.upper()
    names = [name for name in results.columns if str(name).upper().startswith(start)
             and (frequency is None or str(name).upper().endswith(f'({frequency.upper()})'))]
    return results[names[0]] if names else None


class MissingOccupantInputs(ValueError):
    """The results of a simulation have not the outputs of the schedules of the People objects from which
    :func:`set_of_results` reads the inputs of the occupants (:func:`add_people_input_outputs` requests them)."""


def _people_input_columns(results, zone: str, people: dict, needed: Sequence[str],
                          frequency: Optional[str]) -> Dict[str, Any]:
    """The inputs of the occupants of a zone in each row of the results of a simulation, from the outputs of the
    schedules of its People objects (:func:`people_inputs`), as the hook of the SET reads them in each timestep
    (:meth:`SetSetpointHook.zone_inputs`): ``{'met': array, 'clo': array, 'air_speed': array}`` (those of ``needed``),
    with NaN where the hook would calculate no SET (an activity level of 0, a negative clothing insulation or air
    speed, or a clothing insulation of the dynamic clothing model of 0).

    :raises ValueError: If the results have not an output that it needs.
    """
    import numpy as np

    missing: List[str] = []

    def column(key: str, variable: str):
        found = _results_column(results, key, variable, frequency)
        if found is None:
            missing.append(f'{variable} of {key!r}')
            return np.full(len(results), np.nan)
        return found.to_numpy(dtype=float)

    inputs: Dict[str, Any] = {}
    if 'met' in needed:
        activity = column(people['activity'], 'Schedule Value')
        inputs['met'] = np.where(activity > 0, activity / MET_ACTIVITY_LEVEL, np.nan)
    if 'clo' in needed:
        source = people['clothing_source']
        scheduled = dynamic = None
        if source in ('schedule', 'method'):
            scheduled = column(people['clothing'], 'Schedule Value')
            scheduled = np.where(scheduled >= 0, scheduled, np.nan)
        if source in ('dynamic', 'method'):
            dynamic = column(people['occupants'], _CLOTHING_VALUE_OUTPUT)
            dynamic = np.where(dynamic > 0, dynamic, np.nan)
        if source == 'method':
            method = column(people['clothing_method_schedule'], 'Schedule Value')
            inputs['clo'] = np.where(method == 2, dynamic, scheduled)
        else:
            inputs['clo'] = scheduled if source == 'schedule' else dynamic
    if 'air_speed' in needed:
        speed = column(people['air_speed'], 'Schedule Value')
        inputs['air_speed'] = np.where(speed >= 0, speed, np.nan)
    if missing:
        raise MissingOccupantInputs(
            f'The results have not the outputs of the inputs of the occupants of the zone {zone} '
            f'({"; ".join(missing)}): request them before the simulation with '
            f'accim.sim.people.add_thermal_comfort_outputs(building, occupant_inputs=True), or with '
            f'accim.sim.comfort_hooks.add_people_input_outputs(building).')
    return inputs


def set_of_results(results, hook: SetSetpointHook, keys: Optional[Dict[str, str]] = None,
                   frequency: Optional[str] = None, people: Optional[Dict[str, dict]] = None):
    """The SET of the zones of a hook of the SET in each row of the results of a simulation (task G3 of the review of
    accim 1.2.0): :func:`standard_effective_temperature` of the outputs *Zone Mean Air Temperature*, *Zone Mean Radiant
    Temperature* and *Zone Air Relative Humidity* of each zone (those that :func:`apply_set_setpoints` requests), with
    the metabolic rate, clothing insulation, air speed and posture of the hook. The outputs of each row are those of the
    timestep or hour (means), so this SET is that of the row, while the output ``SET_<zone>`` of the hook (with either
    method since 2026-12-23) is that of the values that its sensors read: the mean air temperature of the previous
    timestep, the relative humidity of its last system timestep, and the mean radiant temperature of the timestep
    itself (with them, this function gives the output of the hook; with those of each row, 0.105 and 0.113 K away on
    average and 0.95 and 1.33 K at most in a week of July of the sample model with comfort standard 24, measured on
    2026-11-19 with its windows closed on its design days: ``tests/core/test_people_set_inputs.py``).

    With a hook that reads inputs of the occupants from the People objects (``met``, ``clo`` or ``air_speed`` None),
    those of each row are the values of the schedules of the People objects of each zone in the results (task S4 of the
    review of accim 1.2.0, option (ii)): the *Schedule Value* of their activity level schedule (divided by
    :data:`MET_ACTIVITY_LEVEL`), of their air velocity schedule and of their clothing insulation schedule, or, with the
    dynamic clothing model of ASHRAE 55, the output *Zone Thermal Comfort Clothing Value* of their occupants (with
    CalculationMethodSchedule, one of them as the calculation method schedule says), which
    :func:`add_people_input_outputs` requests; and, without ``position``, the posture of the metabolic rate of each row
    ('sitting' with 1.2 met or less). The rows in which the hook would calculate no SET (an activity level or a
    clothing insulation of the dynamic model of 0) are NaN. These inputs are those of the row, and the clothing
    insulation of the dynamic model that of the row itself, while the hook takes that of the previous timestep.

    With a hook with ``air_speed_heating``, the SET of each row is that of the occupants who have the air speed of
    their fans only when they need it, as that of the hook: the SET with the air speed of the heating setpoint while
    it is not above the cooling setpoint of the SET of the hook, and that with the air speed of the fans when it is
    (:class:`SetSetpointHook`).

    :param results: The results: a DataFrame of the CSV file of the simulation (with the names of the columns of
        EnergyPlus, ``BLOCK1:ZONE1:Zone Mean Air Temperature [C](Hourly)``), or its path.
    :param hook: The hook (:class:`SetSetpointHook`).
    :param keys: The key of each zone of the hook in the outputs (``{'Block1_Zone1': 'Block1:Zone1'}``); by default,
        ``hook.keys`` (set by :func:`apply_set_setpoints`), that of ``people``, or the name of the zone with ':' for
        '_'.
    :param frequency: The frequency of the columns ('Hourly', 'TimeStep'...), if the results have several; by default,
        the first column of each output.
    :param people: With a hook that reads inputs from the People objects, the schedules of the People objects of each
        zone (:func:`people_inputs`); by default, ``hook.people`` (set by :func:`apply_set_setpoints` and
        :func:`apply_sun2026_setpoints`).
    :return: A DataFrame with the index of the results and a column ``SET_<zone>`` for each zone (NaN in the rows
        without the three outputs, or without the inputs of the occupants). With a hook of the PMV
        (:class:`PmvSetpointHook`), the values are the PMV of each row, in the columns ``HookPMV_<zone>``.
    :raises ValueError: If the results have not the three outputs of a zone, or, with a hook that reads inputs from the
        People objects, their schedules are not given or the results have not their outputs.
    """
    import numpy as np
    import pandas as pd

    needed = [name for name in ('met', 'clo', 'air_speed') if getattr(hook, name) is None]
    people = dict(people if people is not None else getattr(hook, 'people', None) or {})
    without = [zone for zone in hook.zones if zone not in people] if needed else []
    if without:
        raise ValueError(f'The hook reads {needed} from the People objects of the zones in each timestep: give the '
                         f'schedules of the People objects of the zones {without} (people, as '
                         f'accim.sim.comfort_hooks.people_inputs(building) gives them), whose outputs the results must '
                         f"have; or take its SET from the output SET_<zone> of the hook.")
    if not isinstance(results, pd.DataFrame):
        from accim.data.postprocessing.simulation_csv import read_energyplus_csv
        results = read_energyplus_csv(results)
    keys = dict(keys or hook.keys or {})
    columns = {}
    for zone in hook.zones:
        key = keys.get(zone) or people.get(zone, {}).get('key') or zone.replace('_', ':')
        found = [_results_column(results, key, variable, frequency) for variable in _SET_ZONE_VARIABLES]
        if any(column is None for column in found):
            missing = [variable for variable, column in zip(_SET_ZONE_VARIABLES, found) if column is None]
            raise ValueError(f'The results have not the outputs {missing} of the zone {zone} (key {key!r}).')
        air, radiant, humidity = (column.to_numpy(dtype=float) for column in found)
        valid = ~(np.isnan(air) | np.isnan(radiant) | np.isnan(humidity))
        values = np.full(len(results), np.nan)
        if not needed:
            if valid.any():
                values[valid] = np.asarray(hook.zone_set(air[valid], radiant[valid], humidity[valid]), dtype=float)
            columns[f'{hook._index_output}_{zone}'] = values
            continue
        # The inputs of the occupants of each row: those of the hook, or those of the People objects of the zone
        inputs = _people_input_columns(results, zone, people[zone], needed, frequency)
        met, clo, air_speed = (np.asarray(inputs[name], dtype=float) if name in inputs
                               else np.full(len(results), float(getattr(hook, name)))
                               for name in ('met', 'clo', 'air_speed'))
        valid &= ~(np.isnan(met) | np.isnan(clo) | np.isnan(air_speed))
        # The posture of the hook, or that of the metabolic rate of each row (SetSetpointHook.posture)
        sitting = (np.full(len(results), hook.position == 'sitting') if hook.position is not None
                   else np.nan_to_num(met, nan=0.0) <= 1.2)
        for position, rows in (('sitting', valid & sitting), ('standing', valid & ~sitting)):
            if rows.any():
                values[rows] = np.asarray(_occupant_set(
                    hook, air[rows], radiant[rows], air_speed[rows], humidity[rows], met[rows], clo[rows], position),
                    dtype=float)
        columns[f'{hook._index_output}_{zone}'] = values
    return pd.DataFrame(columns, index=results.index)
