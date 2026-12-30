# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The fallback of the EMS for the setpoints of the SET of a hook: those of comfort standard 24, INT Sun2026 SET (way
(a) of proposal A6 of ``notes/PROPUESTAS_MEJORAS_post_1.1.0_v03.md``, the P2 entry of ``TODO.md`` of task F1) and,
since 2026-12-10, those of :func:`accim.sim.comfort_hooks.apply_set_setpoints` whose hook reads the inputs of the
occupants from the People objects and takes the mean radiant temperature of each zone. It is a feedback of the
setpoints of the operative temperature on the SET of the previous timestep that EnergyPlus calculates (the Pierce model
of the People object of each zone), which the EMS of EnergyPlus runs, and so the backend of the Python API without the
hook (:func:`accim.sim.comfort_hooks.apply_sun2026_setpoints` and ``apply_set_setpoints`` with ``ems_fallback=True``).

In each timestep, the program ``SetSETFeedback_<zone>``, which ``RunACCIS_<zone>`` runs right before
``ApplyHookSetpoints_<zone>`` (:mod:`accim.sim.ems.hook_setpoints`), does nothing if a hook ran in the timestep: the
hook runs before the EMS programs and sets ``HookSetpoints_<zone>`` to 1 when it gives the setpoints of the zone (those
of the inversion of the SET of pythermalcomfort), and to -1 when it gives none (without the values of its sensors, or
with an activity level of 0: the setpoints are then those of the ACCIS, as in the model without the fallback; since
the review of 2026-11-18), so the backend of the API with the hook gives the results of the model without the
fallback.
Otherwise, if EnergyPlus has calculated the SET of the zone in the previous timestep (``SET_Pierce_<zone>``, the output
*Zone Thermal Comfort Pierce Model Standard Effective Temperature* of its People object, above 0) and the activity
level of its People object is above 0 (``SET_Act_<zone>``, as the hook), it estimates each setpoint as the operative
temperature whose SET would be the setpoint of the SET if the SET grew by ``Slope`` kelvin per kelvin of operative
temperature, with the other conditions of the zone::

    EstimateAHST = <zone>_OpT + (SET heating setpoint − SET_Pierce_<zone>)/Slope
    EstimateACST = <zone>_OpT + (SET cooling setpoint − SET_Pierce_<zone>)/Slope

with ``<zone>_OpT`` the operative temperature of the zone (the sensor of the ACCIS), both of the previous timestep, and
moves each setpoint (``HookAHST_<zone>`` and ``HookACST_<zone>``) a fraction ``Relaxation`` of the way to its estimate
(in the first timestep of each environment with the SET, to the estimate itself), bounded to ``temperature_range``; it
sets ``HookSetpoints_<zone>`` to 1, so that ``ApplyHookSetpoints_<zone>`` gives them to the ACCIS as those of a hook.
The estimates do not depend on the setpoints, so the setpoints do not drift while the zone floats between them. While
the thermostat holds the zone at a setpoint, the error of its SET is multiplied by 1 − Relaxation·s/Slope in each
timestep, s being the growth of the SET per kelvin of the operative temperature that the thermostat changes (with the
air temperature, the mean radiant temperature of the previous timestep), so the setpoint converges to that of the SET if
Relaxation·s/Slope < 2, without overshoot if it is below 1. Measured with pythermalcomfort on 2026-11-18 (30 to 90 % of
relative humidity, 0.1 to 1.2 m/s, 1.0 to 1.2 met, 0.5 to 1.0 clo, operative temperatures of 16 to 32 °C and mean
radiant temperatures 0 to 4 K above them), s is 0.66 to 4.0, 1.27 in the median (0.95 with still air, 1.6 with 1.2
m/s, 4.0 at 32 °C, 90 % and 1.2 m/s): with the defaults, Relaxation 0.5 (:data:`DEFAULT_RELAXATION`) and Slope 1.0
(:data:`DEFAULT_SLOPE`, about that with still air), it converges in all of them. The proposal (a gain of about 0.8 on
the setpoint of the previous timestep) did not converge above s = 2.5 and drifted while the zone floated; the first
version of this module, a gain of 0.5 on the estimate itself, put the setpoint far from the zone at half its distance
(4.2 K above that of the hook, the heating setpoints of a week of July of the sample model, with its VRF systems of
before 2026-11-19, sized with its windows open on its winter design day).

The setpoint near which the zone is converges to that of the SET; the other one is an extrapolation, as good as the
slope: measured on 2026-12-29 with the model of the measurement of section 4.9.3 of the detailed use (the output IDF of
AddAccis of the sample model in Seville, INT EN16798, category II, comfort mode 3, with a minimum heating setpoint of
18 °C in Block1:Zone1; EnergyPlus 25.1, the defaults, the People objects of the sample model, 1.06 met, 0.137 m/s, 0.5
clo in July and 1.0 clo in January), against the setpoints of the hook (without the tolerance, every timestep of a
week): in July, the cooling setpoints 0.18 and 0.20 K above them on average (0.38 and 0.39 K in absolute value, 1.1 K
at the 95th percentile) and the heating setpoints 0.38 and 0.39 K above; in January, with the zones floating between
the setpoints (the SET grows by about 0.65 K per K with 1.0 clo), the cooling setpoints 0.93 and 0.92 K below and the
heating setpoints of Block1:Zone2 1.4 K above (those of Block1:Zone1 at its minimum, as those of the hook); the
operative temperatures of the zones 0.15 K below those of the hook in July (1.9 and 1.8 K at most, in the first
timesteps of the week, and 1.3 and 1.5 K after its first day) and 0.09 and 0.11 K above them in January (at most 6.1
and 5.9 K, mostly in timesteps in which the windows of the model, which open above 24 °C, were open in one of the
two simulations only); and the occupied hours within the band 53.7 and 46.7 h against 53.5 and 46.0 h in July, and
all of them (60 h) in January, as with the hook. Without the hook, EnergyPlus sizes the HVAC systems with the setpoints
of the comfort standard of the zones, so they are not those of the model with its hook: in this one, the cooling loads
of the zones are 9.5 % smaller. The measurement of 2026-11-18 (the cooling setpoints 0.00 and 0.02 K above those of the
hook in July, the heating setpoints of Block1:Zone2 2.2 K above in January) was made with the VRF systems of the sample
model about 100 times too big, sized with its windows open on its winter design day (before
:mod:`accim.sim.ems.design_days`), whose fans kept the zones warm; its first measurement, with category III and without
the minimum, was not that of section 4.9.3 (the review of 2026-11-18 found it).

It also sets the outputs of the hook of comfort standard 24 from the SET of EnergyPlus: ``SET_<zone>`` (the SET of the
previous timestep), ``TSV_causal_<zone>`` (0.11·SET − 2.6), ``HoursInCausalBand_<zone>`` (the length of the timestep if
the zone is occupied, ``Occ_count_<zone>``, and its SET is within the band) and ``SETsaturated_<zone>`` (the length of
the timestep if a setpoint is at a limit of ``temperature_range``). Without the SET of the previous timestep (in the
first timestep of each environment), or with an activity level of 0 or less, the setpoints are those of the comfort
standard of the zone, as without the hook, ``SETsaturated_<zone>`` and ``HoursInCausalBand_<zone>`` are 0, and
``SET_<zone>`` and ``TSV_causal_<zone>`` keep their values (finding A5 of the self-audit of 2026-11-11, as the hook).
The SET is that of the Pierce model of EnergyPlus, not that of pythermalcomfort of the hook: near 1 met, about 0.03 to
0.11 K above it (E-F1, ``notes/decisions.md``, measured again on 2026-11-19), more at higher activity levels.

Since 2026-12-23, it also sets the outputs of the setpoints of the SET of the zone (``SET Heating Setpoint_<zone>`` and
``SET Cooling Setpoint_<zone>``, the EMS global variables ``SET_H_SP_<zone>`` and ``SET_C_SP_<zone>``:
:data:`accim.sim.comfort_hooks.SET_SETPOINT_OUTPUTS`) to the two numbers of its estimates, in every timestep in which no
hook ran, with the SET of the previous timestep or without it; with the hook, the hook sets them, to the same numbers.

With the setpoints of ``apply_set_setpoints`` (since 2026-12-10), the setpoints of the SET of the feedback are the two
numbers of the study, which the model keeps (``set_heating_setpoint`` and ``set_cooling_setpoint``,
:mod:`accim.sim.ems.hook_arguments`), and the feedback sets ``SET_<zone>`` and ``SETsaturated_<zone>`` only: those
setpoints have no causal TSV (:func:`program_lines` with ``band`` None). Its SET is that of the People objects, whose
schedules the Pierce model of EnergyPlus takes: so the fallback is for the hooks that read the metabolic rate, the
clothing insulation and the air speed from them (``met``, ``clo`` and ``air_speed`` None, with ``method='bisection'``
and ``tr_mode='zone'``), and not for those with numbers of them, whose setpoints the SET of EnergyPlus would not follow.
Measured on 2026-12-29 against that hook (the sample model with the ACCIS in Seville, full air-conditioning, EnergyPlus
25.1, pythermalcomfort 4.8.1, setpoints of the SET of 21 and 27 °C, the People objects of the model: 1.06 met, 0.137
m/s, 0.5 clo in summer and 1.0 clo in winter; every timestep after the first day, in its two zones;
``tests/core/test_set_fallback.py`` reproduces the runs of three days): from 15 to 17 July, the cooling setpoints of the
timesteps with the cooling coil on in both simulations 0.06 K below those of the hook on average (0.14 and 0.15 K at
most), those of all the timesteps 0.15 K above (0.22 and 0.23 K in absolute value) and the heating setpoints 0.03 and
0.02 K below, the operative temperatures 0.08 K below, and the electricity for cooling 8.8 % below, since the cooling
loads of the zones with which EnergyPlus sizes the systems are 10 % smaller without the hook (2.6 % below with those of
the hook); from 8 to 10 January, with the zones floating between the setpoints, the cooling setpoints 0.62 and 0.61 K
below and the heating setpoints 0.99 and 1.02 K above with the default slope, and within 0.01 K and 0.08 and 0.07 K
below with a slope of 0.78 K per K, which fits the 1.0 clo of winter as 1.0 fits the 0.5 clo of summer. With the
windows of the model closed all the time, the electricity for cooling of a week was 9.0 % below that of the hook in July
and 5.4 % below in January; with them, which open above 24 °C with a control of their own, the two simulations open them
in different timesteps, and the energies of the week of January are far apart (385 against 243 MJ of electricity for
cooling). With 1.2 met in the People objects, the cooling setpoints were 0.9 K below those of the hook in July (the SET
of EnergyPlus, above). Section 4.9.2 of the detailed use has all the numbers.
"""

import os
import re
from typing import Dict, List, Optional, Sequence, Tuple, Union

__all__ = ['DEFAULT_RELAXATION', 'DEFAULT_SLOPE', 'PIERCE_SENSOR_PREFIX', 'PROGRAM_PREFIX', 'feedback_zones',
           'feedback_zones_of_file', 'program_lines', 'set_set_feedback_code', 'zones_needing_a_hook']

#: The program of each zone of the feedback is this prefix and the name of the zone
PROGRAM_PREFIX = 'SetSETFeedback_'
#: The EMS sensor of each zone with the SET of the Pierce model of its People object is this prefix, '_' and the zone
PIERCE_SENSOR_PREFIX = 'SET_Pierce'
#: The fraction of the way to its estimate that each setpoint goes in each timestep (see the module)
DEFAULT_RELAXATION = 0.5
#: The slope of the SET with the operative temperature of the estimates of the setpoints, K/K (see the module)
DEFAULT_SLOPE = 1.0
#: The output of EnergyPlus of the SET of the Pierce model
_PIERCE_SET_OUTPUT = 'Zone Thermal Comfort Pierce Model Standard Effective Temperature'
_RUN_PREFIX = 'run '


def _number(value: float) -> str:
    """A number in an Erl line (as Python writes it)."""
    return repr(float(value))


def program_lines(zone: str, heating_set: float, cooling_set: float, band: Optional[Tuple[float, float]],
                  relaxation: float, slope: float, temperature_range: Tuple[float, float],
                  tsv_slope: Optional[float], tsv_intercept: Optional[float],
                  activity: Optional[str] = None, setpoints: Optional[Tuple[str, str]] = None) -> List[str]:
    """The lines of the program SetSETFeedback_<zone> (see the module).

    :param heating_set: The heating setpoint of the SET (°C).
    :param cooling_set: The cooling setpoint of the SET (°C).
    :param band: The SET of the limits of the band of TSV of the hours within it (°C), with comfort standard 24; None
        for the setpoints of the SET without a causal TSV (those of ``apply_set_setpoints``, since 2026-12-10): the
        program then sets neither ``TSV_causal_<zone>`` nor ``HoursInCausalBand_<zone>``, which those models have not.
    :param relaxation: The fraction of the way to the estimate that each setpoint goes in each timestep.
    :param slope: The slope of the SET with the operative temperature of the estimates (K/K).
    :param temperature_range: The range of the setpoints of the operative temperature (°C).
    :param tsv_slope: The slope of the causal TSV with the SET; ``tsv_intercept``, its intercept (not used with
        ``band`` None).
    :param activity: The EMS sensor of the activity level of the People object of the zone, if the feedback skips the
        timesteps in which it is 0 or less, as the hook does (``SET_Act_<zone>``); None for none.
    :param setpoints: The EMS global variables of the outputs of the setpoints of the SET of the zone, heating and
        cooling (``SET_H_SP_<zone>`` and ``SET_C_SP_<zone>``, since 2026-12-23), which the program sets to
        ``heating_set`` and ``cooling_set`` in every timestep in which no hook ran; None for none (the models
        prepared before, which have not those outputs).
    """
    from accim.sim.ems.hook_setpoints import zone_variables

    flag, heating, cooling = zone_variables(zone)
    pierce = f'{PIERCE_SENSOR_PREFIX}_{zone}'
    saturated = f'SETsaturated_{zone}'
    hours = f'HoursInCausalBand_{zone}'
    low, high = (_number(value) for value in temperature_range)
    lines = [f'if {flag} == 0']
    if setpoints is not None:
        # The outputs of the setpoints of the SET: the numbers of the estimates below, with or without the SET of the
        # previous timestep (averaged outputs)
        lines += [f'set {setpoints[0]} = {_number(heating_set)}', f'set {setpoints[1]} = {_number(cooling_set)}']
    lines += [f'if {pierce} > 0' + (f' && {activity} > 0' if activity else ''),
             f'set EstimateAHST = {zone}_OpT+({_number(heating_set)}-{pierce})/{_number(slope)}',
             f'set EstimateACST = {zone}_OpT+({_number(cooling_set)}-{pierce})/{_number(slope)}',
             # The first timestep of the environment with the SET (InitHookSetpoints sets them to 0): the estimates
             f'if {heating} == 0 && {cooling} == 0',
             f'set {heating} = EstimateAHST',
             f'set {cooling} = EstimateACST',
             'else',
             f'set {heating} = {heating}+{_number(relaxation)}*(EstimateAHST-{heating})',
             f'set {cooling} = {cooling}+{_number(relaxation)}*(EstimateACST-{cooling})',
             'endif',
             f'set {saturated} = 0']
    for variable in (heating, cooling):
        lines += [f'if {variable} < {low}', f'set {variable} = {low}', f'set {saturated} = ZoneTimeStep',
                  f'elseif {variable} > {high}', f'set {variable} = {high}', f'set {saturated} = ZoneTimeStep',
                  'endif']
    lines += [f'set {flag} = 1',
              f'set SET_{zone} = {pierce}']
    if band is not None:
        # The outputs of the causal SET model of comfort standard 24
        lines += [f'set TSV_causal_{zone} = {_number(tsv_slope)}*{pierce}+({_number(tsv_intercept)})',
                  f'if Occ_count_{zone} > 0 && {pierce} >= {_number(band[0])} && {pierce} <= {_number(band[1])}',
                  f'set {hours} = ZoneTimeStep',
                  'else',
                  f'set {hours} = 0',
                  'endif']
    lines += ['else',
              f'set {saturated} = 0']
    if band is not None:
        lines += [f'set {hours} = 0']
    lines += ['endif',
              'endif']
    return lines


def feedback_zones(idf) -> List[str]:
    """The zones of a model with the feedback (the program SetSETFeedback_<zone>)."""
    prefix = PROGRAM_PREFIX.upper()
    return [str(p.Name)[len(PROGRAM_PREFIX):] for p in idf.idfobjects['EnergyManagementSystem:Program']
            if str(p.Name).upper().startswith(prefix)]


#: The programs SetSETFeedback_<zone> in the text of an IDF file
_PROGRAM_IN_FILE = re.compile(rf'^\s*EnergyManagementSystem:Program\s*,\s*{re.escape(PROGRAM_PREFIX)}([^,;!\s]+)\s*,',
                              re.IGNORECASE | re.MULTILINE)


def feedback_zones_of_file(path: Union[str, os.PathLike]) -> List[str]:
    """The zones with the feedback of the model of an IDF file, read from its text, without eppy (as
    :func:`accim.sim.ems.hook_setpoints.hook_zones_of_file`); none if the file cannot be read."""
    try:
        with open(path, 'r', encoding='utf-8', errors='ignore') as file:
            text = file.read()
    except OSError:
        return []
    return _PROGRAM_IN_FILE.findall(text)


def set_set_feedback_code(idf, people: Dict[str, str], heating_set: float, cooling_set: float,
                          band: Optional[Tuple[float, float]], relaxation: float, slope: float,
                          temperature_range: Tuple[float, float], tsv_slope: Optional[float],
                          tsv_intercept: Optional[float], activity_prefix: Optional[str] = None,
                          setpoint_prefixes: Optional[Tuple[str, str]] = None) -> None:
    """Add the feedback to the zones of a model prepared for the setpoints of the SET of a hook (with the objects of
    the hook and the Pierce model in its People objects: :func:`accim.sim.comfort_hooks.apply_sun2026_setpoints`, of
    comfort standard 24, or ``apply_set_setpoints``): the sensor of the SET of the Pierce model of each zone, its
    program SetSETFeedback_<zone>, and the line that runs it in RunACCIS_<zone> right after SetAST, before
    ApplyHookSetpoints_<zone>. In a model that has it already, its programs are written again.

    :param people: The name of the People object of each zone (the key of its outputs), by the name of the zone in the
        EMS objects.
    :param heating_set: The setpoints of the SET, the band (None for the setpoints without a causal TSV), the gain,
        the range and the line of the causal TSV: see :func:`program_lines`.
    :param activity_prefix: The prefix of the EMS sensors of the activity level of the People objects of the zones
        (``SET_Act``: the sensor of each zone is the prefix, '_' and the zone), whose timesteps with 0 or less the
        feedback skips; None for none.
    :param setpoint_prefixes: The prefixes of the EMS global variables of the outputs of the setpoints of the SET of
        the zones, heating and cooling (``('SET_H_SP', 'SET_C_SP')``: the variable of each zone is the prefix, '_' and
        the zone), which the feedback sets when no hook runs (since 2026-12-23); None for none.
    """
    from accim.sim.ems.hook_setpoints import set_missing_hook_code
    from accim.sim.ems.programs import add_program, set_program_lines
    from accim.sim.ems.setpoint_limits import _insert_run_line

    for zone, key in people.items():
        sensor = f'{PIERCE_SENSOR_PREFIX}_{zone}'
        if idf.getobject('EnergyManagementSystem:Sensor', sensor) is None:
            idf.newidfobject('EnergyManagementSystem:Sensor', Name=sensor,
                             OutputVariable_or_OutputMeter_Index_Key_Name=key,
                             OutputVariable_or_OutputMeter_Name=_PIERCE_SET_OUTPUT)
        name = f'{PROGRAM_PREFIX}{zone}'
        lines = program_lines(zone, heating_set, cooling_set, band, relaxation, slope, temperature_range, tsv_slope,
                              tsv_intercept, f'{activity_prefix}_{zone}' if activity_prefix else None,
                              (tuple(f'{prefix}_{zone}' for prefix in setpoint_prefixes)
                               if setpoint_prefixes else None))
        existing = idf.getobject('EnergyManagementSystem:Program', name)
        if existing is None:
            add_program(idf, name, lines)
        else:
            set_program_lines(existing, lines)
        _insert_run_line(idf, zone, f'{_RUN_PREFIX}{name}', 'run SetAST')
    # The zones with the feedback need no hook, so the model does not say that it is missing
    set_missing_hook_code(idf)


def zones_needing_a_hook(hook_zones: Sequence[str], feedback: Sequence[str]) -> List[str]:
    """The zones prepared for a hook that need it: those without the feedback."""
    with_feedback = {zone.upper() for zone in feedback}
    return [zone for zone in hook_zones if zone.upper() not in with_feedback]
