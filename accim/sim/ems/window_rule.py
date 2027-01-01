# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The rule that decides when the windows open in mixed mode by comparing temperatures
(``mixed_mode_control='rule'``, :mod:`accim.sim.ems.mixed_mode_control`; asked by the author on 2026-12-26 and
2026-12-27: that the occupied hours are kept within the limits of comfort by the windows or by the HVAC system, and that
the rule is made of relations between the variables, with no number of air changes to choose).

In every timestep of HVAC mode 2, with OutT the outdoor air temperature, AirT, RadT and OpT the air, mean radiant and
operative temperatures of the zone, VST its ventilation setpoint and AHST and ACST its setpoints (with their tolerance):

**With the windows closed, they open if all of this is true** (in brackets, the value of ``WinReason_<zone>``, the
output ``Window Decision_<zone>``, when it is the first that is not; it is 1 with the windows open, and 0 without
occupants or on a design day):

- [2] OutT < AirT: the outdoor air is cooler than the air that it replaces. (Not than OpT: the coil keeps the zone at
  its setpoint with an air cooler than its surfaces, so an outdoor air cooler than OpT can still warm the zone.)
- [3] OpT > VST and RadT - drop > VST: the zone stays above its ventilation setpoint.
- [4] (OutT + RadT - drop)/2 > AHST: it would not be cold even if all of its air were outdoor air.
- [5] The warmest that the zone is expected to be is below ACST: the larger of RadT - effect x (RadT - OutT) and
  (RadT + OutT + excess)/2. If the coil was not cooling, the smaller of it and of the trend of the zone, 2 x OpT - its
  previous value.
- [6] It was not being heated, the wind speed and the minimum outdoor temperature allow it, and the opening factor of
  the windows would not be 0.

**With the windows open, they stay open if** the outdoor air was cooler than the air of the zone, RadT > VST, the trend
of the zone, 2 x OpT - its previous value, is between AHST and ACST (for the cold, in the first timestep after opening,
OpT itself: the change of opening is not a trend), and [6]. Otherwise they close, and the thermostat has its setpoints
back. While they are open it has none (100 and -100 °C), so nothing heats nor cools the zone.

The comparison of the outdoor air with that of the zone is then of the same moment, the previous timestep, which is the
last one whose AirT the EMS knows: with the windows open the air of the zone is nearly the outdoor air, so on a morning
that warms by 0.1 K in 10 minutes the outdoor air of now is above the air of the zone of then, although it is cooler
than that of now. Until 2026-12-28 the outdoor air was always that of now, and the windows closed and opened again
within the hour in those mornings: in a year of the sample model with permanent occupancy and ventilation control 0, 126
and 361 times in its two zones in Seville and 449 and 789 in Tampa, against 0 and 1 and 0 and 2 now (the author asked
for the change that day).

What the rule expects comes from what each zone did in its last opening, which the program measures:

- *effect*, (RadT - OpT)/(RadT - OutT): how much the operative temperature falls for each kelvin between the surfaces
  and the outdoor air. The smallest of the last opening, measured only with the surfaces 1 K or more warmer than the
  outdoor air (:data:`LEAST_DIFFERENCE`: otherwise it is a quotient of two numbers close to 0) and the outdoor air
  farther from them than the air of the zone, and in the timesteps in which RadT - OutT > ACST - AHST or, if the opening
  followed the cooling, in the first one that can be measured whatever that difference. If the windows would open less
  than when it was measured (ventilation controls 2 and 3), it is reduced in proportion.
- *excess*, AirT - OutT in the last timestep with the windows open: how much warmer than the outdoor air the heat gains
  keep the air of the zone; increased in proportion if the windows would open less.
- *drop*, how much RadT fell in the first timestep of the last opening.

Until the first measurement, the drop and the excess are 0 and the effect 1/4 (the air halfway between the outdoor air
and the surfaces, with the windows open in full; less in proportion with less opening): the only assumption of the
rule. The state starts again at the beginning of each environment (``InitWindowRule``; the program of the zone also runs
it if nothing has set the state, in the timesteps that EnergyPlus simulates before the first environment: EnergyPlus
26.1 stopped there until 2026-12-28).

What keeps the windows closed is not measured again until they open, so the rule forgets it (since 2026-12-31): after 24
hours with occupants and with them closed (:data:`FORGETS_AFTER`), the drop and the excess are 0 again, and the effect
is 1/4 again if it was less. A larger effect, which opens them, is kept: that opening measures it. Until that day, one
timestep could keep them closed for months: in a year of a sample house in Seville, always occupied and with ventilation
control 0, the surfaces of its ground floor fell 4.1 K in the ten minutes that its windows were open on 30 January, and
they did not open again. The coil cooled that floor for 2,350 hours with an outdoor air more than 4 K cooler than the
zone, and the house used 9,484 kWh, instead of 8,342 now. In cold weather, the first opening after forgetting the drop
can take the zone below AHST for a timestep, as the first one of the year can: in a year of the sample model always
occupied in London (category III), by more than 0.2 K 28 times in its two zones, and by 0.8 K at most (2 times without
forgetting). Keeping the drop in [4] avoids it, with 1 % more electricity there.

They are 24 hours because what an opening measures is good for the same hours of the next day, and keeps the windows and
the coil from taking turns. In a year of the sample model always occupied in Seville, the windows closed in less than an
hour and the coil was back in less than another after 148 of the 784 changes from the cooling to the windows with 3
hours, 143 of 800 with 12, and 47 of 741 with 24 (43 of 740 without forgetting), for 1 % less electricity with 3 and 12;
in London, Ahmedabad and Tampa, 1.2 to 2.5 times as often with 3 and 12 as with 24, for 2.4 % less at most. The hours
without occupants do not count, since the windows are closed in them whatever the rule expects: counting them, an office
forgot every weekend how much its surfaces fall, and the zones went below their heating setpoint on some Mondays.

The program ``ApplyWindowRule_<zone>`` (:func:`rule_program_lines`) runs in RunACCIS_<zone> after those of accim, and
replaces what they decided for the thermostat and the windows of the zone. It decides for all the windows of the zone
together. With the VRF systems of accim, the EMS reads OpT, AirT and the rates of the coils of the previous timestep,
and OutT and RadT of the timestep itself.

With ventilation control 4 (:mod:`accim.sim.ems.auto_opening`, 2026-12-28), the program of the zone is another
(:func:`automatic_rule_program_lines`): the opening is the one that holds the zone at its ventilation setpoint, so the
windows do not cool it too much, and what the rule expects comes from the heat balance of the air of the zone with which
that opening is calculated. The windows open, and stay open, if all of this is true (with the same values of
``WinReason_<zone>``):

- [2] The outdoor air would take heat from the zone: the air of the zone would be warmer than it. (Would be, and not
  is: with the windows open they are nearly the same in the mornings, and with the comparison of the other ventilation
  controls they would close and open again.)
- [3] The zone needs an opening to be held at its ventilation setpoint.
- [4] With the windows open, OpT > AHST.
- [5] The operative temperature that the zone would have with that opening (the output ``Operative Temperature with the
  Windows Open_<zone>``) is below ACST. It is VST, or what is left if the windows take away less than what the zone
  needs, with the flow of air to expect of them (see that module): open in full, or open a part in a calm, when that
  flow is less than the tenth of the largest one of late on which the opening counts. To open them, it has to be 0.1 K
  below ACST (:data:`AUTOMATIC_MARGIN`): otherwise, when it is about ACST, the windows and the cooling would take turns.
- [6] It was not being heated, and the wind speed and the minimum outdoor temperature allow it.

What the zone is at, OpT, is not in [5] (since 2026-12-29). The first timestep of an opening counts on the largest flow
of late, so the windows open about a third of what the zone needs, and one that its coil kept at ACST goes above it
until the next timestep has measured the flow. If OpT closed them, the windows and the coil would take turns, a timestep
each, where VST is about 1 K below ACST (setpoints 2 K from each other), or where the zone is above ACST when its
occupants arrive. And [5] does not need it: if the windows go on giving less than what the zone needs, what is expected
of them becomes what the zone is at (with a steady balance they are the same), and they close. In the mixed mode of the
setpoints based on the PMV (:mod:`accim.sim.pmv_mixed_mode`), what the zone is at counts after the first half an hour.

**In the zones that nothing cools** (with the existing HVAC systems, 'ex_mm', those whose equipment only heats and those
that have none: :func:`accim.sim.hvac.existing.zones_without_cooling`), neither program has [5], nor what only [5]
needs (the effect, the excess and the calms): the windows open, and stay open, however warm the zone is expected to be,
because it would be warmer with them closed (since 2026-12-29, accepted by the author). The other conditions are the
same, [4] too: with ventilation controls 0 to 3, whose openings do not look at how much air the zone needs, the windows
of a zone above its cooling setpoint stay closed if it would be cold with all of its air from outdoors.

Measured (2026-12-29; a year of the sample model in Seville, EN 16798-1 category II, electricity of the HVAC system
of ventilation controls 0 and 2): 5,328 and 5,908 kWh, against 8,251 and 7,596 kWh with 'default' and 9,311 kWh
without opening the windows; no occupied hour was outside the setpoints by more than 0.2 K once the first half an hour
of each arrival had passed, and one of the 686 changes from the cooling to the windows took a zone above its cooling
setpoint, by 0.01 K. In six climates, 21 of its 3,567 changes did, by 0.30 K at most. Where the windows take away little
heat, more changes fail: in the house above, 691 of 870, by 0.6 K at most and nearly all for one timestep.

It does not stop the equipment that does not follow the thermostat of the zone. accim does not open the doors between
zones: they keep the control of the model.
"""

import warnings
from dataclasses import dataclass
from typing import Iterable, List, Sequence, Tuple

from accim._stack_level import find_stack_level

__all__ = [
    'AUTOMATIC_MARGIN',
    'AUTOMATIC_OUTPUTS',
    'FORGETS_AFTER',
    'INIT_PROGRAM',
    'INITIAL_EFFECT',
    'LEAST_DIFFERENCE',
    'PROGRAM_PREFIX',
    'STATE',
    'RuleNames',
    'automatic_rule_lines',
    'automatic_rule_program_lines',
    'check_rule_code',
    'init_program_lines',
    'rule_lines',
    'rule_program_lines',
    'set_rule_code',
    'start_lines',
]

PROGRAM_PREFIX = 'ApplyWindowRule_'
#: The program that sets the state of the zones at the beginning of each environment
INIT_PROGRAM = 'InitWindowRule'
#: The effect of opening before the first measurement: the air of the zone halfway between the outdoor air and the
#: surfaces, and its operative temperature halfway between that air and the surfaces
INITIAL_EFFECT = 0.25
#: The least that the surfaces have to be warmer than the outdoor air to measure the effect (K)
LEAST_DIFFERENCE = 1
#: The hours with occupants and the windows closed after which the rule stops expecting less of them than before the
#: first measurement
FORGETS_AFTER = 24
#: The state of each zone (``<variable>_<zone>``): the timesteps that its windows have been open, whether the opening
#: followed the cooling (2) or not (1; 0 once the effect is measured), the effect and the opening factor with which it
#: was measured, the excess, the last opening factor, the drop, the temperatures of the previous timestep, and the hours
#: with occupants that the windows have been closed
STATE = ('WinSteps', 'WinFrom', 'WinEffect', 'EffectAt', 'AirOver', 'OpenPrev', 'RadTDrop', 'OpTPrev', 'OutTPrev',
         'RadTPrev', 'WinShut')
#: The other global variables of each zone: the decision, and copies of what the program reads, for the outputs
_REPORTED = ('WinReason', 'AirTRead', 'RadTRead')
#: Those of the zones with ventilation control 4: the decision, and what the zone would be at with the windows open,
#: which is an output of these zones (``<output>_<zone>``: the EMS variable, ``<variable>_<zone>``, and its units)
_REPORTED_AUTOMATIC = ('WinReason', 'OpTIfOpen')
AUTOMATIC_OUTPUTS = {'Operative Temperature with the Windows Open': ('OpTIfOpen', 'C')}
#: How much below the cooling setpoint what is expected with that ventilation control has to be to open the windows (K)
AUTOMATIC_MARGIN = 0.1
_RUN_PREFIX = 'run '
_LAST_LINE = 'set ACST_{zone} = ACST'


@dataclass(frozen=True)
class RuleNames:
    """What the lines of the rule (:func:`rule_lines`, and :func:`automatic_rule_lines` with the automatic opening) read
    of a zone, as the program that has them calls it: that of the ACCIS (:func:`rule_program_lines` and
    :func:`automatic_rule_program_lines`) or that of the setpoints based on the PMV (:mod:`accim.sim.pmv_mixed_mode`).

    :ivar zone: The name of the zone in the EMS objects, that of its state (:data:`STATE`).
    :ivar operative: Its operative temperature (OpT; as the other two, of the previous timestep).
    :ivar air: The temperature of its air (AirT; '' with the automatic opening, which does not compare it).
    :ivar radiant: Its mean radiant temperature (RadT).
    :ivar outdoor: The outdoor air temperature (OutT).
    :ivar heating_setpoint: Its setpoints, as operative temperatures (AHST, ACST and VST).
    :ivar cooling_setpoint: (idem)
    :ivar ventilation_setpoint: (idem)
    :ivar closed: The condition with which its windows are closed whatever the temperatures are (no occupants...).
    :ivar cooled: The condition that its HVAC system cooled in the previous timestep; '' in a zone that nothing cools.
    :ivar not_cooled: And its opposite.
    :ivar heated: The condition that it heated.
    :ivar wind: The wind speed at the zone.
    :ivar max_wind: The largest with which its windows open.
    :ivar min_outdoor: The outdoor air temperature at or below which they stay closed.
    """

    zone: str
    operative: str
    air: str
    radiant: str
    outdoor: str
    heating_setpoint: str
    cooling_setpoint: str
    ventilation_setpoint: str
    closed: str
    cooled: str
    not_cooled: str
    heated: str
    wind: str
    max_wind: str
    min_outdoor: str


def rule_lines(names: RuleNames, opened: Sequence[str], closed: Sequence[str]) -> List[str]:
    """The lines of the rule for a zone (see the module), after those that set ``WinOpening``, the opening factor that
    its windows would have: what the last timestep measures, what the rule expects, the decision
    (``WinReason_<zone>``) and the state for the next timestep.

    :param opened: The lines of what the program does with the windows open.
    :param closed: And with them closed.
    """
    n, z = names, names.zone
    low, high, vst = n.heating_setpoint, n.cooling_setpoint, n.ventilation_setpoint

    def if_cooled(*lines: str) -> Tuple[str, ...]:
        """The lines of [5], which a zone that nothing cools does not have."""
        return lines if n.cooled else ()

    return [
        f'set OpTNext = 2*{n.operative} - OpTPrev_{z}',
        # What the last timestep with the windows open measures
        f'if WinSteps_{z} == 1',
        f'set RadTDrop_{z} = @Max 0 (RadTPrev_{z} - {n.radiant})',
        'endif',
        *if_cooled(
            f'if (WinSteps_{z} > 0) && (({n.radiant} - OutTPrev_{z}) > '
            f'(@Max {LEAST_DIFFERENCE} (2*(@Abs ({n.radiant} - {n.operative})))))',
            f'if (WinFrom_{z} == 2) || (({n.radiant} - OutTPrev_{z}) > ({high} - {low}))',
            f'set WinEffNow = ({n.radiant} - {n.operative})/({n.radiant} - OutTPrev_{z})',
            f'if (WinFrom_{z} > 0) || (WinEffNow < WinEffect_{z})',
            f'set WinEffect_{z} = WinEffNow',
            f'set EffectAt_{z} = OpenPrev_{z}',
            'endif',
            f'set WinFrom_{z} = 0',
            'endif',
            'endif'),
        # The outdoor air with which that of the zone is compared, and the warmest and the coldest that the zone is
        # expected to be with the windows open
        f'set OutTWith = {n.outdoor}',
        f'if WinSteps_{z} > 0',
        f'set OutTWith = OutTPrev_{z}',
        *if_cooled(f'set AirOver_{z} = {n.air} - OutTPrev_{z}'),
        f'set RadTOpen = {n.radiant}',
        *if_cooled('set HotIfOpen = OpTNext'),
        'set ColdIfOpen = OpTNext',
        f'if WinSteps_{z} == 1',
        f'set ColdIfOpen = {n.operative}',
        'endif',
        'else',
        f'set RadTOpen = {n.radiant} - RadTDrop_{z}',
        *if_cooled(
            f'set WinEffNow = WinEffect_{z}',
            f'if WinOpening < EffectAt_{z}',
            f'set WinEffNow = WinEffect_{z}*WinOpening/EffectAt_{z}',
            'endif',
            f'set HotIfOpen = {n.radiant} - WinEffNow*({n.radiant} - {n.outdoor})',
            f'set AirOverNow = AirOver_{z}',
            f'if (WinOpening > 0) && (WinOpening < OpenPrev_{z})',
            f'set AirOverNow = AirOver_{z}*OpenPrev_{z}/WinOpening',
            'endif',
            f'set HotIfOpen = @Max HotIfOpen (({n.radiant} + {n.outdoor} + AirOverNow)/2)',
            f'if {n.not_cooled}',
            'set HotIfOpen = @Min OpTNext HotIfOpen',
            'endif'),
        f'set ColdIfOpen = ({n.outdoor} + RadTOpen)/2',
        'endif',
        # The decision, and why
        f'set WinReason_{z} = 1',
        f'if {n.closed}',
        f'set WinReason_{z} = 0',
        f'elseif OutTWith >= {n.air}',
        f'set WinReason_{z} = 2',
        f'elseif (RadTOpen <= {vst}) || ((WinSteps_{z} == 0) && ({n.operative} <= {vst}))',
        f'set WinReason_{z} = 3',
        f'elseif ColdIfOpen <= {low}',
        f'set WinReason_{z} = 4',
        *if_cooled(f'elseif HotIfOpen >= {high}', f'set WinReason_{z} = 5'),
        f'elseif ({n.heated}) || ({n.outdoor} <= {n.min_outdoor}) || ({n.wind} > {n.max_wind})',
        f'set WinReason_{z} = 6',
        'elseif WinOpening <= 0',
        f'set WinReason_{z} = 6',
        'endif',
        f'if WinReason_{z} == 1',
        *if_cooled(
            f'if WinSteps_{z} == 0',
            f'set WinFrom_{z} = 1',
            f'if {n.cooled}',
            f'set WinFrom_{z} = 2',
            'endif',
            'endif'),
        f'set WinSteps_{z} = WinSteps_{z} + 1',
        f'set WinShut_{z} = 0',
        *opened,
        f'set OpenPrev_{z} = WinOpening',
        'else',
        f'set WinSteps_{z} = 0',
        *closed,
        # What keeps them closed is not measured again until they open: after some hours with occupants, no less is
        # expected of them than before the first measurement
        f'if WinReason_{z} > 0',
        f'set WinShut_{z} = WinShut_{z} + ZoneTimeStep',
        'endif',
        f'if WinShut_{z} > {FORGETS_AFTER - 0.01}',
        f'set RadTDrop_{z} = 0',
        *if_cooled(
            f'set AirOver_{z} = 0',
            f'if WinEffect_{z} < ({INITIAL_EFFECT}*EffectAt_{z})',
            f'set WinEffect_{z} = {INITIAL_EFFECT}',
            f'set EffectAt_{z} = 1',
            'endif'),
        'endif',
        'endif',
        f'set OpTPrev_{z} = {n.operative}',
        f'set OutTPrev_{z} = {n.outdoor}',
        f'set RadTPrev_{z} = {n.radiant}',
    ]


def start_lines(zone: str, program: str = INIT_PROGRAM) -> List[str]:
    """The lines that start the state of a zone if nothing has: the first timesteps that EnergyPlus runs are before the
    beginning of the first environment.

    :param program: The program that starts the state of the zones (:func:`init_program_lines`).
    """
    return [f'if EffectAt_{zone} > 0', 'else', f'run {program}', 'endif']


def _names(zone: str, existing_hvac: bool, cooling: bool) -> RuleNames:
    """What the programs of the ACCIS call what the rule reads of a zone (the arguments of
    :func:`rule_program_lines`)."""
    z = zone
    cooled = f'{z}_LoadToSetpoint < 0' if existing_hvac else f'{z}_CoolCoil > 0'
    not_cooled = f'{z}_LoadToSetpoint >= 0' if existing_hvac else f'{z}_CoolCoil <= 0'
    return RuleNames(
        zone=z, operative=f'{z}_OpT', air=f'{z}_AirT', radiant=f'{z}_RadT', outdoor=f'{z}_OutT',
        heating_setpoint='roundedAHST', cooling_setpoint='roundedACST', ventilation_setpoint='VST',
        closed=f'(Occ_count_{z} == 0) || (DesignDay == 1)',
        cooled=cooled if cooling else '', not_cooled=not_cooled if cooling else '',
        heated=f'{z}_LoadToSetpoint > 0' if existing_hvac else f'{z}_HeatCoil > 0',
        wind=f'{z}_WindSpeed', max_wind='MaxWindSpeed', min_outdoor='MinOutTemp')


def rule_program_lines(zone: str, windows: Sequence[str], existing_hvac: bool = False,
                       cooling: bool = True) -> List[str]:
    """The lines of ApplyWindowRule_<zone> (see the module).

    :param zone: The name of the zone in the EMS objects.
    :param windows: Those of its windows.
    :param existing_hvac: True with the existing HVAC systems ('ex_mm'), whose heating and cooling are read from the
        load to the setpoints of the thermostat of the zone.
    :param cooling: False if they cannot cool the zone (:func:`accim.sim.ems.programs.programs_without_cooling`).
    """
    z = zone
    names = _names(z, existing_hvac, cooling)
    return [
        'if HVACmode == 2',
        *start_lines(z),
        f'set AirTRead_{z} = {z}_AirT',
        f'set RadTRead_{z} = {z}_RadT',
        # The opening factor that the windows would have
        'set WinOpening = 1',
        f'if (VentCtrl > 1) && ({z}_OutT < {z}_OpT)',
        f'set WinOpening = {windows[0]}_MyVOF',
        'endif',
        *rule_lines(
            names,
            opened=[f'set VentHours_{z} = 1*ZoneTimeStep',
                    f'set ACST_Act_{z} = 100',
                    f'set AHST_Act_{z} = -100',
                    *(f'set {window}_VentOpenFact = WinOpening' for window in windows)],
            closed=[f'set VentHours_{z} = 0',
                    *(f'set {window}_VentOpenFact = 0' for window in windows),
                    f'if (Occ_count_{z} > 0) || (DesignDay == 1)',
                    f'set ACST_Act_{z} = roundedACST',
                    f'set AHST_Act_{z} = roundedAHST',
                    'else',
                    f'set ACST_Act_{z} = 100',
                    f'set AHST_Act_{z} = -100',
                    'endif']),
        'endif',
    ]


def automatic_rule_program_lines(zone: str, windows: Sequence[str], existing_hvac: bool = False,
                                 cooling: bool = True) -> List[str]:
    """The lines of ApplyWindowRule_<zone> in the zones with ventilation control 4 (see the module), which gives the
    windows the opening that SetAutoOpening_<zone> has calculated (:mod:`accim.sim.ems.auto_opening`).

    :param zone: The name of the zone in the EMS objects.
    :param windows: Those of its windows.
    :param existing_hvac: As in :func:`rule_program_lines`.
    :param cooling: (idem)
    """
    z = zone
    names = _names(z, existing_hvac, cooling)
    return [
        'if HVACmode == 2',
        *automatic_rule_lines(
            names,
            opened=[f'set VentHours_{z} = 1*ZoneTimeStep',
                    f'set ACST_Act_{z} = 100',
                    f'set AHST_Act_{z} = -100',
                    *(f'set {window}_VentOpenFact = AutoOpening_{z}' for window in windows),
                    f'set AutoOpenPrev_{z} = AutoOpening_{z}'],
            closed=[f'set VentHours_{z} = 0',
                    *(f'set {window}_VentOpenFact = 0' for window in windows),
                    f'set AutoOpenPrev_{z} = 0',
                    f'if (Occ_count_{z} > 0) || (DesignDay == 1)',
                    f'set ACST_Act_{z} = roundedACST',
                    f'set AHST_Act_{z} = roundedAHST',
                    'else',
                    f'set ACST_Act_{z} = 100',
                    f'set AHST_Act_{z} = -100',
                    'endif']),
        'endif',
    ]


def automatic_rule_lines(names: RuleNames, opened: Sequence[str], closed: Sequence[str],
                         just_open: str = '') -> List[str]:
    """The lines of the rule for a zone whose windows open what its heat balance says (see the module), after those that
    calculate that opening (:func:`accim.sim.ems.auto_opening.opening_lines`): what the zone would be at with it
    (``OpTIfOpen_<zone>``), the decision (``WinReason_<zone>``) and the outdoor air temperature for the next timestep.

    :param opened: The lines of what the program does with the windows open (``AutoOpening_<zone>``), which keep that
        opening for the next timestep, in ``AutoOpenPrev_<zone>``.
    :param closed: And with them closed, with an opening of 0.
    :param just_open: The condition that the windows, which are open, opened so little ago that the zone is not yet at
        what they do to it. With one, they stay open then with the condition to open them, and afterwards if the zone is
        below its cooling setpoint too. '' (the ACCIS) for none: what the zone is at does not close them, and what is
        expected of them counts on how little they open in a calm.
    """
    from accim.sim.ems.auto_opening import _CALM

    n, z, vst = names, names.zone, names.ventilation_setpoint
    # With a flow below a tenth of the largest one of late (a calm), the opening counts on that tenth. Unless the zone
    # needs more than that, the windows then open only a part, and take away that part of what they would open in full
    calm = [
        f'set AutoCalm = (AutoMost_{z}/{_CALM})*(2*{vst} - ({n.radiant} + {n.outdoor}))',
        f'if (AutoTakes < AutoMost_{z}/{_CALM}) && (AutoHeat_{z} < AutoCalm)',
        f'set AutoTakes = AutoTakes*AutoHeat_{z}/AutoCalm',
        'endif',
    ] if n.cooled and not just_open else []
    # The warmest that the zone is expected to be, with a margin to open the windows
    margin = f'set HotIfOpen = OpTIfOpen_{z} + {AUTOMATIC_MARGIN}'
    warmest = [f'if AutoOpenPrev_{z} > 0', f'set HotIfOpen = OpTIfOpen_{z}', 'else', margin, 'endif']
    if just_open:
        # ... and, once they have been open for some time, also what it is
        warmest = [f'if AutoOpenPrev_{z} <= 0', margin, f'elseif {just_open}', margin, 'else',
                   f'set HotIfOpen = @Max OpTIfOpen_{z} {n.operative}', 'endif']
    too_warm = [f'elseif HotIfOpen >= {n.cooling_setpoint}', f'set WinReason_{z} = 5']
    return [
        # The operative temperature with the windows open as much as the zone needs: the ventilation setpoint, and what
        # the heat that they would not remove warms the air above it (or cools it, if there is none to remove), divided
        # by 2. It is that with the flow to expect, and not with the one that the opening counts on
        f'set AutoLeft = AutoHeat_{z}',
        'set AutoTakes = 0',
        f'if AutoOpening_{z} > 0',
        f'set AutoTakes = AutoUsual_{z}',
        *calm,
        f'set AutoLeft = @Max 0 (AutoHeat_{z} - AutoTakes*(2*{vst} - ({n.radiant} + {n.outdoor})))',
        'endif',
        f'set OpTIfOpen_{z} = {vst} + AutoLeft/(2*(AutoPerK_{z} + AutoLeak_{z} + AutoTakes))',
        *(warmest if n.cooled else ()),
        # The decision, and why
        f'set WinReason_{z} = 1',
        f'if {n.closed}',
        f'set WinReason_{z} = 0',
        f'elseif OpTIfOpen_{z} <= ({n.radiant} + {n.outdoor})/2',
        f'set WinReason_{z} = 2',
        f'elseif AutoOpening_{z} <= 0',
        f'set WinReason_{z} = 3',
        f'elseif (AutoOpenPrev_{z} > 0) && ({n.operative} <= {n.heating_setpoint})',
        f'set WinReason_{z} = 4',
        *(too_warm if n.cooled else ()),
        f'elseif ({n.heated}) || ({n.outdoor} <= {n.min_outdoor}) || ({n.wind} > {n.max_wind})',
        f'set WinReason_{z} = 6',
        'endif',
        f'if WinReason_{z} == 1',
        *opened,
        'else',
        *closed,
        'endif',
        f'set AutoOutTPrev_{z} = {n.outdoor}',
    ]


def init_program_lines(zones: Iterable[str]) -> List[str]:
    """The lines of InitWindowRule, run at the beginning of each environment: the windows closed and nothing
    measured. The initial effect is that of windows open in full (``EffectAt`` = 1): less with less opening."""
    initial = {'WinEffect': INITIAL_EFFECT, 'EffectAt': 1}
    return [f'set {variable}_{zone} = {initial.get(variable, 0)}' for zone in zones for variable in STATE]


def _run_program(idf, zone: str):
    from accim.sim.ems.inputs import RUN_PROGRAM_PREFIX

    return idf.getobject('EnergyManagementSystem:Program', f'{RUN_PROGRAM_PREFIX}{zone}')


def _existing_hvac(idf, zone: str) -> bool:
    return idf.getobject('EnergyManagementSystem:Sensor', f'{zone}_LoadToSetpoint') is not None


def check_rule_code(idf, zones: Iterable[str]) -> None:
    """Raise the ValueError that :func:`set_rule_code` would raise for a model whose zones ``zones`` are to have the
    rule, before anything changes.

    :raises ValueError: If a zone is not in mixed mode, or its programs are not those of this version of accim.
    """
    from accim.sim.ems.programs import get_program_lines

    mixed_mode = idf.getobject('EnergyManagementSystem:Program', 'SetVST') is not None
    for zone in zones:
        if not mixed_mode:
            raise ValueError(f"mixed_mode_control='rule' is of mixed mode (the script types 'vrf_mm' and 'ex_mm'): the "
                             f'zone {zone!r} has no windows that accim opens.')
        program = _run_program(idf, zone)
        sensors = ['DesignDay', *(f'{zone}_{name}' for name in ('OpT', 'OutT', 'WindSpeed'))]
        sensors += ([f'{zone}_LoadToSetpoint'] if _existing_hvac(idf, zone)
                    else [f'{zone}_CoolCoil', f'{zone}_HeatCoil'])
        if (program is None or _LAST_LINE.format(zone=zone) not in get_program_lines(program)
                or any(idf.getobject('EnergyManagementSystem:Sensor', name) is None for name in sensors)):
            raise ValueError(f'The EMS programs of the zone {zone!r} are not those of mixed mode of this version of '
                             f"accim: mixed_mode_control='rule' cannot be written in it. Add the ACCIS with this "
                             f'version of accim to the model without it.')


def set_rule_code(idf) -> None:
    """Write the program ApplyWindowRule_<zone> of the zones of a model whose input ``MixedModeCtrl`` is 1, with the
    line that runs it in RunACCIS_<zone>, its EMS global variables and the program InitWindowRule with its calling
    manager; and remove those of the other zones. A zone without windows that accim opens has none, with a warning. In
    the zones with ventilation control 4 it is that of :func:`automatic_rule_program_lines`, whose state is that of
    :mod:`accim.sim.ems.auto_opening`.

    The sensors and the outputs are those of :func:`accim.sim.ems.mixed_mode_control.set_mixed_mode_control_code`.

    :raises ValueError: As :func:`check_rule_code`.
    """
    from accim.sim.ems.auto_opening import zones_with_automatic_opening
    from accim.sim.ems.inputs import input_programs
    from accim.sim.ems.mixed_mode_control import RULE, zones_with_control
    from accim.sim.ems.objects import remove_ems_objects
    from accim.sim.ems.programs import (add_program, get_program_lines, programs_without_cooling, set_program_lines,
                                        zone_windows)
    from accim.sim.ems.setpoint_limits import _declared

    wanted = list(zones_with_control(idf, RULE))
    check_rule_code(idf, wanted)
    windows = {zone: zone_windows(idf, zone) for zone in wanted}
    without = [zone for zone in wanted if not windows[zone]]
    if without:
        warnings.warn(f"The zones {without} have mixed_mode_control='rule' and no windows that accim opens: their "
                      f'programs do not change.', UserWarning, stacklevel=find_stack_level())
    written = [zone for zone in wanted if windows[zone]]
    others = [zone for zone in input_programs(idf) if zone not in written]
    # The zones whose windows open what ventilation control 4 says have the state of its programs
    automatic = zones_with_automatic_opening(idf)
    measuring = [zone for zone in written if zone not in automatic]
    remove_ems_objects(idf, programs=[*(f'{PROGRAM_PREFIX}{zone}' for zone in others),
                                      *([] if measuring else [INIT_PROGRAM])],
                       variables=[f'{name}_{zone}' for zone in others for name in (*STATE, *_REPORTED_AUTOMATIC)]
                       + [f'{name}_{zone}' for zone in written
                          for name in (STATE if zone in automatic else _REPORTED_AUTOMATIC[1:])])
    if not written:
        return
    declared = _declared(idf)
    new = [f'{name}_{zone}' for zone in written
           for name in ((*STATE, *_REPORTED) if zone in measuring else _REPORTED_AUTOMATIC)
           if f'{name}_{zone}'.upper() not in declared]
    for start in range(0, len(new), 10):
        idf.newidfobject('EnergyManagementSystem:GlobalVariable',
                         **{f'Erl_Variable_{n}_Name': name for n, name in enumerate(new[start:start + 10], start=1)})
    programs = [(f'{PROGRAM_PREFIX}{zone}', (automatic_rule_program_lines if zone in automatic else rule_program_lines)(
        zone, windows[zone], _existing_hvac(idf, zone), not programs_without_cooling(idf, zone))) for zone in written]
    programs += [(INIT_PROGRAM, init_program_lines(measuring))] if measuring else []
    for name, lines in programs:
        existing = idf.getobject('EnergyManagementSystem:Program', name)
        if existing is None:
            add_program(idf, name, lines)
        elif get_program_lines(existing) != lines:
            set_program_lines(existing, lines)
    for zone in written:
        # After the programs of the zone and of its windows, whose decisions it replaces
        program, line = _run_program(idf, zone), f'{_RUN_PREFIX}{PROGRAM_PREFIX}{zone}'
        lines = [existing for existing in get_program_lines(program) if existing != line]
        position = lines.index(_LAST_LINE.format(zone=zone))
        lines.insert(position, line)
        if lines != get_program_lines(program):
            set_program_lines(program, lines)
    if measuring and idf.getobject('EnergyManagementSystem:ProgramCallingManager', INIT_PROGRAM) is None:
        idf.newidfobject('EnergyManagementSystem:ProgramCallingManager', Name=INIT_PROGRAM,
                         EnergyPlus_Model_Calling_Point='BeginNewEnvironment', Program_Name_1=INIT_PROGRAM)
