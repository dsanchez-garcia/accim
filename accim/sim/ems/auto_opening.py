# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The automatic opening of the windows in mixed mode (``ventilation_control=4``, asked by the author on 2026-12-28):
the ventilation setpoint is that of ventilation controls 0 and 2, and in every timestep the EMS calculates how much the
windows of a zone have to open to hold it there, instead of opening them in full or as much as the difference between
the indoor and outdoor temperatures says. It acts in HVAC mode 2, with ``mixed_mode_control`` 'default' and 'rule'.

**The calculation.** The opening is the heat that has to leave the air of the zone for the zone to be at its ventilation
setpoint, VST, divided by the heat that its windows would take away open in full, between 0 and 1. With OutT the outdoor
air temperature and RadT the mean radiant temperature of the zone, whose operative temperature is the mean of that of
its air and of RadT:

1. The air has to be at ``wanted = 2·VST - RadT`` for the zone to be at VST.
2. *Heat to remove* (W): the heat that the air gets from the people, the equipment and the lights, from its surfaces,
   from the other zones and, if the HVAC system neither heated nor cooled, from it (its fan, and the outdoor air of its
   own that it brings), which are the terms of the heat balance of the air of the zone that EnergyPlus reports; plus 4.5
   W for each m³ of the zone and each kelvin that the air is above *wanted* (less, if it is below). That last term is
   what it takes to bring the air there (:func:`init_program_lines`): for each kelvin that the air cools, its surfaces
   give it about 2.5 W/m³ more (2.1 to 3.6 in the sample model), and the air itself has to lose 2 W/m³ to do it in 10
   minutes (with longer timesteps, less: what it has to lose to do it in one). The infiltration takes away its part of
   it: ``leak·(wanted - OutT)``.
3. *Heat fully open* (W): ``flow·(wanted - OutT)``, what the outdoor air that enters by the windows would take away.
4. If there is no heat to remove, the windows are closed; and if it is more than what they take away open in full (or
   the outdoor air is not cooler than *wanted*), they open in full.

*leak* and *flow* (W/K) are measured: the balance of EnergyPlus has what the outdoor air took away in the previous
timestep, for each kelvin between the air of the zone and the outdoor air. With the windows closed, that is *leak*; with
them open, what it is above the last *leak*, for each unit of opening, is *flow*. When the most of it was infiltration
(unless *flow* was more than all of it), and when they were open less than 1 % (what enters by the cracks of a window
nearly closed is not the flow of an open one), *flow* stays as it was, and the infiltration of that timestep is the
difference.

Nobody gives these numbers: each zone measures its own in every timestep, with the wind, the stack effect, its windows
and its neighbours of that moment. What the measurement of a timestep gets wrong, the next one corrects: ``leak +
flow·opening`` is always what the outdoor air has just taken away for each kelvin, so at VST, where the term of the 4.5
W is 0, the opening changes only if the heat that the air gets is another.

**With the windows closed** there is no flow to measure, and the last one says little of that of some hours later (in
the sample model and in a sample house in Seville, the correlation of the flows of two moments is 0.83 with an hour
between them, 0.56 with three and less than 0.2 with twelve). So each zone remembers two:

- *The largest flow of late*, which the first timestep of an opening counts on. The windows then open less than what
  they need and not more, and the next timestep has measured the flow. A larger one than it takes its place at once, and
  a smaller one brings it closer, with a time constant of a week (:data:`_WEEK`).
- *The flow to expect*, with which 'rule' decides whether to open them is worth it: the last one during three hours
  (:data:`_VALID`), and then the usual one, a third of the largest (:data:`_LARGEST`), as it is in those two models.

With the windows open, the opening counts on a tenth of the largest flow or more (:data:`_CALM`): in a calm they would
be open in full, and when the wind came back they would cool the zone some kelvins in a timestep. They open less than
what the zone needs then, and 'rule' has it in what it expects of them (:mod:`accim.sim.ems.window_rule`).

The only assumption is the flow until the first opening of each environment: that of 40 air changes per hour with the
windows open in full (:data:`INITIAL_FLOW`), and three times that for the first opening. The first flow measured says
how large the windows are, and the largest one is then three times it, or that of the 40 air changes per hour if this is
more (it can have been measured in a calm).

**When they open and close.** They open when the zone is above VST and needs an opening of 0.3 % or more to be held
there (:data:`LEAST_TO_OPEN`; with the largest flow of late, so of about 1 % with the usual one), and stay open while it
needs 0.1 % or more (:data:`MIN_OPENING`): with one limit for both, they would open and close by turns in the nights in
which the zone needs an opening of about that. With 1 % to open, as it was at first, the windows stayed closed in the
noons of the winter of Chicago, since with the outdoor air at about 0 °C the zones need less, and with 'rule' the HVAC
system cooled those of the sample model in 41 hours of the year. The other conditions are those of the mode:

- ``'default'``: those that it always had (the HVAC system was off, the zone is below its cooling setpoint and occupied,
  the outdoor air is cooler than the zone and above the minimum outdoor temperature, and the wind speed allows it).
  What changes is that the windows do not close when the zone reaches VST: that is where the opening holds it. In a
  zone that nothing cools (:func:`accim.sim.hvac.existing.zones_without_cooling`), only the heating counts as the HVAC
  system on, and the zone can be above its cooling setpoint.
- ``'rule'`` (:func:`accim.sim.ems.window_rule.automatic_rule_program_lines`): the balance also tells how warm the zone
  would be with that opening, and whether the outdoor air would cool it.

The programs: ``SetAutoOpening_<zone>`` calculates the opening (:func:`opening_program_lines`; the outputs ``Automatic
Opening Heat to Remove_<zone>`` and ``Automatic Opening Heat Fully Open_<zone>``, and ``Automatic Opening
Factor_<zone>``, 0 if the zone needs none), after the programs of the windows of the zone. Then
``ApplyAutoOpening_<zone>`` ('default', :func:`default_program_lines`) or ``ApplyWindowRule_<zone>`` ('rule') decides
whether they open, and gives them that opening. ``InitAutoOpening`` starts the state of the zones (:data:`STATE`) at the
beginning of each environment. Only the zones with this ventilation control have them: the programs of the others do not
change.

The opening is one for all the windows of a zone. It counts on a flow of air proportional to the opening factor: that of
the openings of the AirflowNetwork whose width factor goes from 0 to 1 and whose discharge coefficient is constant, and
that of the ``ZoneVentilation`` objects. With another curve it goes to the same opening in more timesteps.

Measured (2026-12-29; a year of the sample model with permanent occupancy in Seville, London, Chicago and Tampa, EN
16798-1 category II, 6 timesteps per hour): while the windows were open a part, the zones were 0.04 to 0.06 K from VST
on average, and less than 0.2 K 94 to 97 % of the time; with the windows open, 1.0 K below it at most, the first
timestep of each opening included. In Seville, 6,917 kWh of electricity of the HVAC system with 'default' and 6,490 with
'rule', against 9,355 and 6,640 with ventilation control 0, and 726 and 748 openings of its two zones, against 11,095
and 1,900. With 'rule', the HVAC system never cooled with less than 18 °C outdoors in the four climates (in 140 to 822
hours of each zone with ventilation control 0). In a sample house whose windows get nearly no wind in a quarter of the
time, 0.12 to 0.15 K on average, and once 1.6 K below VST. In a week of April, with 2 timesteps per hour, 0.15 to 0.18 K
on average; with 4, 0.07 to 0.10; and with 12 to 60, 0.01 to 0.04.

The mixed mode of the setpoints based on the PMV (:mod:`accim.sim.pmv_mixed_mode`, its ``ventilation_control=4``) opens
its windows by the same lines (:func:`opening_lines`), with the ventilation setpoint of its index turned into an
operative temperature.

Two earlier versions of that day were worse. The first one took the heat from the temperatures of the zone only: as the
air takes half an hour to follow what the windows do, it opened too much and too little by turns in the first hours of
some mornings, and took the zone 2.1 K away from VST. The second one counted on the last flow measured, however old it
was: with one measured in a calm, the windows opened in full, and took the sample model 2.1 K below VST in a timestep,
and the house 3.8 K.
"""

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Sequence

from accim.sim.ems import program_lines as pl

__all__ = [
    'APPLY_PREFIX',
    'AUTOMATIC_OPENING',
    'INITIAL_FLOW',
    'INIT_PROGRAM',
    'LEAST_TO_OPEN',
    'MIN_OPENING',
    'OPENING_PREFIX',
    'OUTPUTS',
    'SENSORS',
    'STATE',
    'OpeningNames',
    'check_auto_opening_code',
    'default_program_lines',
    'has_automatic_opening',
    'init_program_lines',
    'opening_lines',
    'opening_program_lines',
    'remove_automatic_opening',
    'set_auto_opening_code',
    'start_lines',
    'zones_with_automatic_opening',
]

#: The ventilation control (``ventilation_control``, the input ``VentCtrl``) of the automatic opening
AUTOMATIC_OPENING = 4
#: The program that calculates the opening of each zone, and the one that applies it with 'default', are these prefixes
#: and the name of the zone
OPENING_PREFIX = 'SetAutoOpening_'
APPLY_PREFIX = 'ApplyAutoOpening_'
#: The program that sets the state of the zones at the beginning of each environment
INIT_PROGRAM = 'InitAutoOpening'
#: What it takes to bring the air of a zone 1 K down, W/(K·m³) (see the module): the heat of its surfaces, and that of
#: the air itself in 10 minutes (in a timestep, if it is longer)
_SURFACES, _AIR = 2.5, 2
#: The usual flow of the windows open in full until the first measurement, W/(K·m³): that of 40 air changes per hour
INITIAL_FLOW = 13.4
#: What the largest flow of late is, in times the usual one; the time constant with which it is forgotten, in hours (a
#: week); and how many times smaller than it the least flow that the opening counts on is
_LARGEST, _WEEK, _CALM = 3, 168, 10
#: The hours after the windows close in which the last flow measured is the one to expect, and the most of them that
#: count when the largest one is forgotten
_VALID = 3
#: The smallest opening, with less than which the windows close, and the least that they open if they were closed
MIN_OPENING = 0.001
LEAST_TO_OPEN = 0.003
#: The state of each zone (``<variable>_<zone>``): the flow of its windows open in full (W/K) that the opening counts
#: on, the largest one of late (0 until the first measurement), the one to expect and the hours since it was measured
#: (:data:`_VALID` at most); that of its infiltration (W/K); the opening of the windows and the outdoor air temperature
#: in the previous timestep; and what it takes to bring its air 1 K down (W/K), which does not change
STATE = ('AutoFlow', 'AutoMost', 'AutoUsual', 'AutoShut', 'AutoLeak', 'AutoOpenPrev', 'AutoOutTPrev', 'AutoPerK')
#: The other global variables of each zone: the opening and the two heats that it is the quotient of, and a copy of the
#: mean radiant temperature that the program reads, for the outputs
_REPORTED = ('AutoOpening', 'AutoHeat', 'AutoFull', 'RadTRead')
#: The outputs of the EMS of each zone (``<output>_<zone>``): the EMS variable (``<variable>_<zone>``) and its units
OUTPUTS = {
    'Automatic Opening Factor': ('AutoOpening', ''),
    'Automatic Opening Heat to Remove': ('AutoHeat', 'W'),
    'Automatic Opening Heat Fully Open': ('AutoFull', 'W'),
    'Mean Radiant Temperature Read by the EMS': ('RadTRead', 'C'),
}
#: The EMS sensors of each zone that the programs read besides those of accim (``<zone>_<suffix>``). The rates and the
#: temperature are those at the end of the previous timestep, and the mean radiant temperature that of the timestep
SENSORS = {
    'RadT': 'Zone Mean Radiant Temperature',
    'AirEnd': 'Zone Air Temperature',
    'HeatGains': 'Zone Air Heat Balance Internal Convective Heat Gain Rate',
    'HeatSurf': 'Zone Air Heat Balance Surface Convection Rate',
    'HeatZones': 'Zone Air Heat Balance Interzone Air Transfer Rate',
    'HeatOut': 'Zone Air Heat Balance Outdoor Air Transfer Rate',
    'HeatSysAir': 'Zone Air Heat Balance System Air Transfer Rate',
    'HeatSysConv': 'Zone Air Heat Balance System Convective Heat Gain Rate',
}
#: The EMS internal variable of the ACCIS with the volume of the air of each zone, m³
_VOLUME = 'ZAV_{zone}'
#: The least difference between the air of the zone and the outdoor air (K), and the smallest opening, with which the
#: flow is measured
_LEAST_DIFFERENCE, _LEAST_MEASURED = 0.5, 0.01
_RUN_PREFIX = 'run '
_VST_PROGRAM = 'SetVST'


def _hvac_off(zone: str, existing_hvac: bool, cooling: bool) -> str:
    """The condition of the programs that the HVAC system of a zone was off in the previous timestep: that it did not
    heat, if it cannot cool the zone."""
    if existing_hvac:
        return f"{zone}_LoadToSetpoint {'==' if cooling else '<='} 0"
    return f'({zone}_CoolCoil <= 0) && ({zone}_HeatCoil <= 0)'


@dataclass(frozen=True)
class OpeningNames:
    """What the lines of the opening (:func:`opening_lines`) read of a zone, as the program that has them calls it: that
    of the ACCIS (:func:`opening_program_lines`) or that of the setpoints based on the PMV
    (:mod:`accim.sim.pmv_mixed_mode`).

    :ivar zone: The name of the zone in the EMS objects, that of its state (:data:`STATE`) and of what the lines set
        (``AutoOpening_<zone>``, ``AutoHeat_<zone>`` and ``AutoFull_<zone>``).
    :ivar operative: Its operative temperature (OpT, of the previous timestep).
    :ivar radiant: Its mean radiant temperature (RadT).
    :ivar outdoor: The outdoor air temperature (OutT).
    :ivar ventilation_setpoint: Its ventilation setpoint, an operative temperature (VST).
    :ivar volume: The volume of its air, m³ (an EMS internal variable).
    :ivar hvac_off: The condition that its HVAC system neither heated nor cooled in the previous timestep.
    :ivar sensor: The names of its other EMS sensors (those of :data:`SENSORS`), with ``{zone}`` and ``{name}`` in the
        place of the zone and of the sensor.
    """

    zone: str
    operative: str
    radiant: str
    outdoor: str
    ventilation_setpoint: str
    volume: str
    hvac_off: str
    sensor: str


def start_lines(zone: str, program: str = INIT_PROGRAM) -> List[str]:
    """The lines that start the state of a zone if nothing has: the first timesteps that EnergyPlus runs are before the
    beginning of the first environment.

    :param program: The program that starts the state of the zones (:func:`init_program_lines`).
    """
    return [f'if AutoPerK_{zone} > 0', 'else', f'run {program}', 'endif']


def opening_program_lines(zone: str, existing_hvac: bool = False, cooling: bool = True) -> List[str]:
    """The lines of SetAutoOpening_<zone>, which calculates the opening of the windows of a zone (see the module).

    :param zone: The name of the zone in the EMS objects.
    :param existing_hvac: True with the existing HVAC systems ('ex_mm'), whose heating and cooling are read from the
        load to the setpoints of the thermostat of the zone.
    :param cooling: False if they cannot cool the zone (:func:`accim.sim.ems.programs.programs_without_cooling`).
    """
    z = zone
    return [
        'if HVACmode == 2',
        *start_lines(z),
        f'set RadTRead_{z} = {z}_RadT',
        *opening_lines(OpeningNames(
            zone=z, operative=f'{z}_OpT', radiant=f'{z}_RadT', outdoor=f'{z}_OutT', ventilation_setpoint='VST',
            volume=_VOLUME.format(zone=z), hvac_off=_hvac_off(z, existing_hvac, cooling), sensor='{zone}_{name}')),
        'endif',
    ]


def opening_lines(names: OpeningNames) -> List[str]:
    """The lines that calculate the opening of the windows of a zone (see the module): what the last timestep measures,
    the heat to remove, the heat that the windows would take away open in full, and their quotient, the opening
    (``AutoOpening_<zone>``; 0 if the zone needs none). The program that has them says afterwards whether the windows
    open, and sets the state for the next timestep: the opening that they have (``AutoOpenPrev_<zone>``) and the outdoor
    air temperature (``AutoOutTPrev_<zone>``).
    """
    n, z, vst = names, names.zone, names.ventilation_setpoint
    air, out, gains, surfaces, zones, system_air, system_heat = (
        n.sensor.format(zone=z, name=name)
        for name in ('AirEnd', 'HeatOut', 'HeatGains', 'HeatSurf', 'HeatZones', 'HeatSysAir', 'HeatSysConv'))
    return [
        # What the outdoor air took away in the previous timestep for each kelvin: the infiltration, if the windows were
        # closed; and with them open, what is above it, for each unit of opening. If the most of it was infiltration,
        # the flow of the windows stays as it was, unless they would have taken away more than there was. And with the
        # windows nearly closed, always: what enters by their cracks is not the flow of an open window
        f'set AutoLeakNow = AutoLeak_{z}',
        f'if (@Abs ({air} - AutoOutTPrev_{z})) > {_LEAST_DIFFERENCE}',
        f'set AutoTotal = @Max 0 ({out}/(AutoOutTPrev_{z} - {air}))',
        f'if AutoOpenPrev_{z} <= 0',
        f'set AutoLeak_{z} = AutoTotal',
        'set AutoLeakNow = AutoTotal',
        f'elseif (AutoOpenPrev_{z} >= {_LEAST_MEASURED}) && '
        f'((AutoTotal >= 2*AutoLeak_{z}) || (AutoFlow_{z}*AutoOpenPrev_{z} > AutoTotal))',
        f'set AutoLeakNow = @Min AutoLeak_{z} (AutoTotal/2)',
        f'set AutoFlow_{z} = (AutoTotal - AutoLeakNow)/AutoOpenPrev_{z}',
        f'set AutoUsual_{z} = AutoFlow_{z}',
        # (the largest one: the first one measured says how large the windows are, unless it was in a calm; and each one
        # counts for the hours since the previous one)
        f'if AutoMost_{z} == 0',
        f'set AutoMost_{z} = @Max ({INITIAL_FLOW}*{n.volume}) ({_LARGEST}*AutoFlow_{z})',
        'endif',
        f'set AutoForget = (ZoneTimeStep + AutoShut_{z})/{_WEEK}',
        f'set AutoMost_{z} = @Max AutoFlow_{z} (AutoMost_{z} - (AutoMost_{z} - AutoFlow_{z})*AutoForget)',
        f'set AutoShut_{z} = 0',
        'else',
        f'set AutoLeakNow = AutoTotal - AutoFlow_{z}*AutoOpenPrev_{z}',
        'endif',
        'endif',
        # With the windows closed there is nothing to measure: the opening counts on the largest flow of late, so that
        # it does not cool the zone too much, and the one to expect is the last one for some hours, and then the usual
        # one
        f'if (AutoOpenPrev_{z} <= 0) && (AutoMost_{z} > 0)',
        f'set AutoFlow_{z} = AutoMost_{z}',
        f'set AutoShut_{z} = @Min {_VALID} (AutoShut_{z} + ZoneTimeStep)',
        f'if AutoShut_{z} > {_VALID - 0.01}',
        f'set AutoUsual_{z} = AutoMost_{z}/{_LARGEST}',
        'endif',
        'endif',
        # The heat to remove for the zone to be at its ventilation setpoint, and what they would remove open in full (at
        # least with a part of the largest flow: with a wind that gives nearly none, they would be open in full when it
        # changed)
        f'set AutoWanted = 2*{vst} - {n.radiant}',
        f'set AutoHeat_{z} = AutoPerK_{z}*({air} - AutoWanted) - AutoLeakNow*(AutoWanted - {n.outdoor})',
        f'set AutoHeat_{z} = AutoHeat_{z} + {gains} + {surfaces} + {zones}',
        # (what the HVAC system gave while it heated or cooled ends when the windows open)
        f'if {n.hvac_off}',
        f'set AutoHeat_{z} = AutoHeat_{z} + {system_air} + {system_heat}',
        'endif',
        f'set AutoFull_{z} = (@Max AutoFlow_{z} (AutoMost_{z}/{_CALM}))*(AutoWanted - {n.outdoor})',
        f'if AutoHeat_{z} <= 0',
        f'set AutoOpening_{z} = 0',
        f'elseif AutoFull_{z} <= AutoHeat_{z}',
        f'set AutoOpening_{z} = 1',
        'else',
        f'set AutoOpening_{z} = AutoHeat_{z}/AutoFull_{z}',
        'endif',
        # The windows close when the zone needs less than the smallest opening; and they do not open below the
        # ventilation setpoint, nor for less than the least
        f'if AutoOpening_{z} < {MIN_OPENING}',
        f'set AutoOpening_{z} = 0',
        f'elseif (AutoOpenPrev_{z} <= 0) && (({n.operative} <= {vst}) || (AutoOpening_{z} < {LEAST_TO_OPEN}))',
        f'set AutoOpening_{z} = 0',
        'endif',
    ]


def default_program_lines(zone: str, windows: Sequence[str], existing_hvac: bool = False,
                          cooling: bool = True) -> List[str]:
    """The lines of ApplyAutoOpening_<zone>, which opens the windows of a zone with ``mixed_mode_control='default'``
    as much as SetAutoOpening_<zone> says (see the module), and replaces what the other programs decided.

    :param zone: The name of the zone in the EMS objects.
    :param windows: Those of its windows.
    :param existing_hvac: As in :func:`opening_program_lines`.
    :param cooling: (idem)
    """
    z = zone
    below = f'({z}_OpT < roundedACST) && ' if cooling else ''
    return [
        'if HVACmode == 2',
        'set AutoVent = 0',
        f'if {_hvac_off(z, existing_hvac, cooling)}',
        f'if {below}({z}_OutT < {z}_OpT) && ({z}_OutT > MinOutTemp)',
        f'if ({z}_WindSpeed <= MaxWindSpeed) && (Occ_count_{z} > 0) && (DesignDay == 0)',
        f'if AutoOpening_{z} > 0',
        'set AutoVent = 1',
        'endif',
        'endif',
        'endif',
        'endif',
        'if AutoVent == 1',
        f'set VentHours_{z} = 1*ZoneTimeStep',
        *(f'set {window}_VentOpenFact = AutoOpening_{z}' for window in windows),
        f'set AutoOpenPrev_{z} = AutoOpening_{z}',
        'else',
        f'set VentHours_{z} = 0',
        *(f'set {window}_VentOpenFact = 0' for window in windows),
        f'set AutoOpenPrev_{z} = 0',
        f'if (Occ_count_{z} > 0) || (DesignDay == 1)',
        f'set ACST_Act_{z} = roundedACST',
        f'set AHST_Act_{z} = roundedAHST',
        'endif',
        'endif',
        f'set AutoOutTPrev_{z} = {z}_OutT',
        'endif',
    ]


def init_program_lines(zones: Iterable[str], volume: str = _VOLUME) -> List[str]:
    """The lines of InitAutoOpening, run at the beginning of each environment: the windows closed, and nothing
    measured.

    :param volume: The EMS internal variable with the volume of the air of a zone, with ``{zone}`` in its place.
    """
    # (ZoneTimeStep, of the EMS of EnergyPlus, is in hours: 1/6 is 10 minutes)
    initial = {'AutoFlow': f'{_LARGEST * INITIAL_FLOW:.1f}*', 'AutoUsual': f'{INITIAL_FLOW}*',
               'AutoPerK': f'({_SURFACES} + {_AIR}*(@Min 1 (1/(6*ZoneTimeStep))))*'}
    return [f'set {variable}_{zone} = '
            + (initial[variable] + volume.format(zone=zone) if variable in initial else '0')
            for zone in zones for variable in STATE]


def zones_with_automatic_opening(idf) -> Dict[str, Dict[str, Any]]:
    """The inputs of the zones of a model in mixed mode with ventilation control 4 (by the names of the zones in the EMS
    objects). The models with full air-conditioning have the input too, which their programs do not use."""
    from accim.sim.ems.inputs import input_programs, read_inputs

    if idf.getobject('EnergyManagementSystem:Program', _VST_PROGRAM) is None:
        return {}
    inputs = {zone: read_inputs(program) for zone, program in input_programs(idf).items()}
    return {zone: own for zone, own in inputs.items() if own.get('VentCtrl') == AUTOMATIC_OPENING}


def has_automatic_opening(idf) -> bool:
    """True if a zone of the model has ventilation control 4, or its programs still are those of when it had it."""
    return bool(zones_with_automatic_opening(idf)) or any(
        str(program.Name).upper().startswith(OPENING_PREFIX.upper())
        for program in idf.idfobjects['EnergyManagementSystem:Program'])


def check_auto_opening_code(idf, zones: Iterable[str]) -> None:
    """Raise the ValueError that :func:`set_auto_opening_code` would raise for a model whose zones ``zones`` are to have
    ventilation control 4, before anything changes.

    :raises ValueError: If the programs of a zone are not those of mixed mode of this version of accim.
    """
    from accim.sim.ems.inputs import RUN_PROGRAM_PREFIX
    from accim.sim.ems.programs import get_program_lines

    vst = idf.getobject('EnergyManagementSystem:Program', _VST_PROGRAM)
    for zone in zones:
        program = idf.getobject('EnergyManagementSystem:Program', f'{RUN_PROGRAM_PREFIX}{zone}')
        sensors = ['DesignDay', *(f'{zone}_{name}' for name in ('OpT', 'OutT', 'WindSpeed'))]
        if not _existing_hvac(idf, zone):
            sensors += [f'{zone}_CoolCoil', f'{zone}_HeatCoil']
        if (program is None or vst is None
                or idf.getobject('EnergyManagementSystem:InternalVariable', _VOLUME.format(zone=zone)) is None
                or not {pl.VST_AT_THE_CENTRE, pl.VST_AT_THE_CENTRE_AUTOMATIC} & set(get_program_lines(vst))
                or any(idf.getobject('EnergyManagementSystem:Sensor', name) is None for name in sensors)):
            raise ValueError(f'The EMS programs of the zone {zone!r} are not those of mixed mode of this version of '
                             f'accim: ventilation_control {AUTOMATIC_OPENING} cannot be written in it. Add the ACCIS '
                             f'with this version of accim to the model without it.')


def _existing_hvac(idf, zone: str) -> bool:
    return idf.getobject('EnergyManagementSystem:Sensor', f'{zone}_LoadToSetpoint') is not None


def _set_ventilation_setpoint(idf, zones: Iterable[str]) -> None:
    """Give the ventilation setpoint of ventilation controls 0 and 2 to that of the automatic opening: in SetVST, if a
    zone of the model has it, and in the programs of the setpoints of the hooks of these zones
    (:mod:`accim.sim.ems.hook_setpoints`). The other models keep their programs, or have them back."""
    from accim.sim.ems.hook_setpoints import VENTILATION_PROGRAM_PREFIX, ventilation_program_lines
    from accim.sim.ems.inputs import input_programs
    from accim.sim.ems.programs import get_program_lines, set_program_lines

    zones = set(zones)
    program = idf.getobject('EnergyManagementSystem:Program', _VST_PROGRAM)
    wanted = [] if program is None else [(program, pl.with_automatic_opening(get_program_lines(program), bool(zones)))]
    for zone in input_programs(idf):
        program = idf.getobject('EnergyManagementSystem:Program', f'{VENTILATION_PROGRAM_PREFIX}{zone}')
        if program is not None:
            wanted.append((program, ventilation_program_lines(zone, automatic=zone in zones)))
    for program, lines in wanted:
        if lines != get_program_lines(program):
            set_program_lines(program, lines)


def set_auto_opening_code(idf) -> None:
    """Write the programs SetAutoOpening_<zone> of the zones of a model with ventilation control 4 and, in those with
    ``mixed_mode_control='default'``, ApplyAutoOpening_<zone>, with the lines that run them in RunACCIS_<zone> right
    after the programs of the windows of the zone, their EMS global variables and the program InitAutoOpening with its
    calling manager; and remove those of the other zones. A zone without windows that accim opens needs none. SetVST
    gets the condition of this ventilation control (:data:`accim.sim.ems.program_lines.VST_AT_THE_CENTRE_AUTOMATIC`) if
    a zone of the model has it.

    With 'rule', the program that applies the opening is that of the rule
    (:func:`accim.sim.ems.window_rule.set_rule_code`). The sensors and the outputs are those of
    :func:`accim.sim.ems.mixed_mode_control.set_mixed_mode_control_code`.

    :raises ValueError: As :func:`check_auto_opening_code`.
    """
    from accim.sim.ems.inputs import input_programs
    from accim.sim.ems.mixed_mode_control import RULE, resulting_control
    from accim.sim.ems.objects import remove_ems_objects
    from accim.sim.ems.programs import (add_program, get_program_lines, programs_without_cooling, set_program_lines,
                                        zone_windows)
    from accim.sim.ems.setpoint_limits import _declared, _insert_run_line

    controls = {zone: resulting_control({}, own) for zone, own in zones_with_automatic_opening(idf).items()}
    check_auto_opening_code(idf, controls)
    _set_ventilation_setpoint(idf, controls)
    windows = {zone: zone_windows(idf, zone) for zone in controls}
    written = [zone for zone in controls if windows[zone]]
    applied = [zone for zone in written if controls[zone] != RULE]
    zones = list(input_programs(idf))
    remove_ems_objects(idf, programs=[*(f'{OPENING_PREFIX}{zone}' for zone in zones if zone not in written),
                                      *(f'{APPLY_PREFIX}{zone}' for zone in zones if zone not in applied),
                                      *([] if written else [INIT_PROGRAM])],
                       variables=[f'{name}_{zone}' for zone in zones if zone not in written
                                  for name in (*STATE, *(name for name in _REPORTED if name.startswith('Auto')))])
    if not written:
        return
    declared = _declared(idf)
    new = [f'{name}_{zone}' for zone in written for name in (*STATE, *_REPORTED)
           if f'{name}_{zone}'.upper() not in declared]
    for start in range(0, len(new), 10):
        idf.newidfobject('EnergyManagementSystem:GlobalVariable',
                         **{f'Erl_Variable_{n}_Name': name for n, name in enumerate(new[start:start + 10], start=1)})
    programs = {INIT_PROGRAM: init_program_lines(written)}
    for zone in written:
        hvac = _existing_hvac(idf, zone), not programs_without_cooling(idf, zone)
        programs[f'{OPENING_PREFIX}{zone}'] = opening_program_lines(zone, *hvac)
        if zone in applied:
            programs[f'{APPLY_PREFIX}{zone}'] = default_program_lines(zone, windows[zone], *hvac)
    for name, lines in programs.items():
        existing = idf.getobject('EnergyManagementSystem:Program', name)
        if existing is None:
            add_program(idf, name, lines)
        elif get_program_lines(existing) != lines:
            set_program_lines(existing, lines)
    for zone in written:
        # After the programs of the windows, whose openings they replace, and before those of the HVAC system
        opening = f'{_RUN_PREFIX}{OPENING_PREFIX}{zone}'
        _insert_run_line(idf, zone, opening, f'{_RUN_PREFIX}SetWindowOperation_{windows[zone][-1]}', move=True)
        if zone in applied:
            _insert_run_line(idf, zone, f'{_RUN_PREFIX}{APPLY_PREFIX}{zone}', opening, move=True)
    if idf.getobject('EnergyManagementSystem:ProgramCallingManager', INIT_PROGRAM) is None:
        idf.newidfobject('EnergyManagementSystem:ProgramCallingManager', Name=INIT_PROGRAM,
                         EnergyPlus_Model_Calling_Point='BeginNewEnvironment', Program_Name_1=INIT_PROGRAM)


def remove_automatic_opening(idf) -> bool:
    """Give ventilation control 0 to the zones of a model with ventilation control 4, which is then as before it had the
    automatic opening.

    :return: True if a zone had it.
    """
    from accim.sim.ems.inputs import input_programs, set_inputs
    from accim.sim.ems.mixed_mode_control import set_mixed_mode_control_code

    had = has_automatic_opening(idf)
    zones = zones_with_automatic_opening(idf)
    for zone, program in input_programs(idf).items():
        if zone in zones:
            set_inputs(program, {'VentCtrl': 0})
    if had:
        set_mixed_mode_control_code(idf)
    return had
