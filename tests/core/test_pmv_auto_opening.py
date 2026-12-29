"""Tests of the automatic opening of the windows in the mixed mode of the setpoints based on the PMV
(``ventilation_control=4`` of :mod:`accim.sim.pmv_mixed_mode`, since 2026-12-29): its argument; the program of a zone in
the Erl interpreter of accim, in a zone whose air follows its heat balance, against the programs of the ACCIS
(:mod:`accim.sim.ems.auto_opening`) and against check 2 of ``verify_accim_simulation``; the models that get it, change
it and lose it; and, with EnergyPlus, that the windows hold the index of the zones at its ventilation setpoint."""
import itertools
import re
import warnings

import numpy as np
import pandas as pd
import pytest

from accim.sim import pmv_mixed_mode as mm
from accim.sim.ems import auto_opening as ao
from accim.sim.ems import window_rule as wr

from . import test_pmv_mixed_mode as pmv_tests
from ._mixed_mode import STEP, erl_of
from .test_pmv_index import ZONES, _energyplus_with_api, _erl, _programs
from .test_pmv_mixed_mode import (CLOSED, HIGH, LOW, WINDOWS, _column, _mixed_mode_model, _names, _objects, _opened,
                                  _simulate, _sorted_objects, needs_energyplus)
from .test_zones_without_cooling import KEYS, _give_ideal_loads, _model, needs_inputs

AUTOMATIC = dict(ventilation_control=4)
#: What the interpreter of the zone 'Z' has: its volume, m³, and the flow of its windows open in full that the first
#: opening counts on, 3 times 40 air changes per hour, W/K
VOLUME = 100.0
FIRST = 3 * 13.4 * VOLUME


def _zone(load=False, rule=False, cooling=True, step=STEP, **state):
    """The interpreter of the program of a zone 'Z' with the automatic opening, with the state of init_mixed_mode, or
    ``state``."""
    erl = pmv_tests._zone(load, rule, cooling=cooling, automatic=True, step=step)
    for name, value in state.items():
        erl.set(f'{name}_Z', value)
    return erl


def _timestep(erl, index, **others):
    """Run the program for a timestep (:func:`test_pmv_mixed_mode._timestep`): the opening of its windows, after
    checking that both have it, and that the thermostat has no setpoints with them open and has its own ones
    otherwise."""
    result = pmv_tests._timestep(erl, index, **others)
    assert result == (_opened(result[0]) if result[0] > 0 else CLOSED)[:-1] + (
        others.get('step', STEP) if result[0] > 0 else 0,)
    return result[0]


class _Room:
    """A zone whose air follows its heat balance (as that of ``test_auto_opening.py``): the heat of its surfaces
    (``film``, W/(K·m³)), its gains (W), that of the outdoor air with its windows open (``changes``, air changes per
    hour in full) and of its infiltration (``leak``), and what the air itself stores. Its index grows with the
    temperatures of its air and of its surfaces, by ``weights`` for each kelvin, from 0 with both at 24.5 °C, and its
    thermostat follows the air temperatures with which it is at its setpoints."""

    def __init__(self, erl, weights=(0.15, 0.15), film=2.8, gains=300.0, changes=100.0, radiant=25.5, outdoor=15.0,
                 step=STEP, leak=0.0, **others):
        self.erl, self.weights, self.film, self.gains, self.changes = erl, weights, film, gains, changes
        self.radiant, self.outdoor, self.hours, self.leak, self.others = radiant, outdoor, step, leak, others
        # With the windows closed for hours, and the outdoor air of now
        flow = leak * 1206 * VOLUME / 3600
        self.air = (film * VOLUME * radiant + gains + flow * outdoor) / (film * VOLUME + flow)
        self.surfaces, self.out, self.opening = film * VOLUME * (radiant - self.air), flow * (outdoor - self.air), 0.0
        self.thermostat = (self.air_at(LOW), self.air_at(HIGH))
        erl.set('AutoOutTPrev_Z', outdoor)

    def air_at(self, index):
        """The air temperature with which the zone has an index, with its surfaces as they are."""
        return 24.5 + (index - self.weights[1] * (self.radiant - 24.5)) / self.weights[0]

    @property
    def index(self):
        return self.weights[0] * (self.air - 24.5) + self.weights[1] * (self.radiant - 24.5)

    def read(self):
        """What the program reads in a timestep: what there was at the end of the previous one."""
        return {**dict(index=self.index, operative=(self.radiant + self.air) / 2, outdoor=self.outdoor,
                       radiant=self.radiant, air=self.air, gains=self.gains, surfaces=self.surfaces, out=self.out,
                       step=self.hours, thermostat=self.thermostat), **self.others}

    def step(self, run=_timestep, **others):
        self.others.update(others)
        self.opening = run(self.erl, **self.read())
        # The thermostat has the setpoints with occupants and with the windows closed
        self.thermostat = ((self.air_at(LOW), self.air_at(HIGH)) if self.others.get('occupants', 2.0) > 0
                           and not self.opening else (-100.0, 100.0))
        capacity = 1206 * VOLUME
        flow, film = (self.changes * self.opening + self.leak) * capacity / 3600, self.film * VOLUME
        stored = capacity / 3600 / self.hours
        self.air = ((film * self.radiant + self.gains + flow * self.outdoor + stored * self.air)
                    / (film + flow + stored))
        self.surfaces, self.out = film * (self.radiant - self.air), flow * (self.outdoor - self.air)
        return self.opening


# The argument -------------------------------------------------------------------------------------------------------

def test_the_argument():
    # The codes of the ACCIS: the opening factor by the difference between the temperatures, what this mixed mode has
    # always had, and the automatic opening
    assert mm.VENTILATION_CONTROLS == (2, ao.AUTOMATIC_OPENING) == (2, 4) and mm.DEFAULTS['ventilation_control'] == 2
    for given in (2, 4, 4.0, None):
        mm.check_arguments(dict(ventilation_control=given))
    # The others are an error that says which argument is the same here
    for wrong in (0, 1, 3, 5, 4.5, '4', True, 'automatic', [4], float('nan')):
        with pytest.raises(ValueError, match=(r"ventilation_control must be 2 \(.*\) or 4 \(.*\) \(zone 'Office'\), "
                                              r'not .*0 is min_opening_factor=1 here, and 1 and 3 .*offset')):
            mm.check_arguments(dict(ventilation_control=wrong), 'Office')
    # By zone, and only in mixed mode
    keys = ['A', 'B']
    for given in (4, {'B': 4}):
        arguments = dict(mm.DEFAULTS, ventilation_control=given)
        with pytest.raises(ValueError, match='ventilation_control=4 needs mixed_mode=True: without it, the EMS does'):
            mm.check_call(False, arguments, keys)
        assert mm.check_call(True, arguments, keys) == arguments
    assert mm.check_call(False, mm.DEFAULTS, keys) == mm.DEFAULTS
    # Its input is only in the zones that have it, as that of 'rule': the models of before have no line of it
    by_zone = mm._zone_arguments(
        dict(mm.DEFAULTS, ventilation_control={'B': 4}, mixed_mode_control={'B': 'rule'}), keys)
    assert not [line for line in mm._input_lines('A', by_zone['A']) if 'control' in line]
    assert mm._input_lines('B', by_zone['B'])[:4] == [
        'set mixed_mode_B = 1', 'set mixed_mode_control_B = 1', 'set ventilation_control_B = 4',
        'set vent_sp_offset_B = 0']


# The programs -------------------------------------------------------------------------------------------------------

#: The zones: the coils of a VRF system of accim, or the load to the setpoints of another HVAC system, that can cool
#: the zone or not; with 'default' and with 'rule'
CASES = [(load, rule, cooling) for load, cooling, rule in itertools.product((False, True), (True, False), (False, True))
         if load or cooling]


@pytest.mark.parametrize('load, rule, cooling', CASES)
def test_the_lines_of_the_program_of_a_zone(load, rule, cooling):
    lines = mm.program_lines('ePMV', 'Z', WINDOWS, load=load, rule=rule, cooling=cooling, automatic=True)
    # The lines of the opening are those of the ACCIS, with the names of this program: after those of its state and
    # those that turn the setpoints of the index into operative temperatures
    off = {(False, True): '(cool_coil_read_Z == 0) && (heat_coil_read_Z == 0)', (True, True): '(load_read_Z == 0)',
           (True, False): '(load_read_Z <= 0)'}[load, cooling]
    own = ao.opening_lines(ao.OpeningNames(
        zone='Z', operative='opt_read_Z', radiant='radt_read_Z', outdoor='outt_read_Z',
        ventilation_setpoint='mm_vsp_t_Z', volume='mm_air_volume_Z', hvac_off=off, sensor='{name}_{zone}'))
    first = lines.index(own[0])
    assert lines[first:first + len(own)] == own
    vsp = 'set mm_vsp_t_Z = opt_read_Z + (mm_vsp - mm_index)/index_per_k_Z'
    # (in a zone that nothing cools, the heating one is then that of its thermostat)
    low = [] if cooling else mm._low_temperature_lines('Z')
    assert lines[first - len(low):first] == low
    assert lines.index('run init_mixed_mode') < lines.index(vsp) == first - len(low) - 1
    # ... and with 'rule', those of its decision
    if rule:
        assert 'set AutoLeft = AutoHeat_Z' in lines and 'elseif AutoOpening_Z <= 0' in lines
        assert ('set WinReason_Z = 5' in lines) == cooling
    # Nothing of the opening factor by the difference between the temperatures, nor of its inputs
    assert not [line for line in lines if 'vof' in line]
    # What it reads of the zone is what the model gives to it: its sensors, with the volume, the setpoints and the
    # index, the people and the inputs
    names = {word[:-2] for line in lines for word in re.findall(r'\b\w+_Z\b', line)}
    given = {line.split()[1][:-2] for line in lines if line.startswith('set ')}
    sensors = {*mm._AUTOMATIC_SENSORS, *mm._ZONE_SENSORS, *(['LoadToSetpoint'] if load else ['CoolCoil', 'HeatCoil'])}
    assert names - given - set(mm.AUTOMATIC_STATE) == sensors | {
        'ePMV', 'ePMV_H_SP', 'ePMV_C_SP', 'People_Occupant_Count', 'mixed_mode', 'vent_sp_offset', 'min_outdoor_temp',
        'max_wind_speed', 'mm_air_volume'}
    assert {variable for variable, _, _ in mm.zone_outputs('ePMV', load, rule, True).values()} <= given | {
        'index_per_k', 'WinReason'}
    # EnergyPlus allows five levels of nested IF blocks
    depth = most = 0
    for line in lines:
        word = line.split()[0].lower()
        depth += (word == 'if') - (word == 'endif')
        most = max(most, depth)
    assert depth == 0 and most <= 5
    # The state of the zones: that of the automatic opening in its place, with the volume of the model
    program = lines
    lines = mm.init_program_lines(['A', 'B'], ['B'])
    assert lines[:len(mm.STATE)] == mm.init_program_lines(['A'])
    assert lines[len(mm.STATE):] == [*ao.init_program_lines(['B'], 'mm_air_volume_{zone}'), 'set index_per_k_B = 0.3',
                                     'set mm_band_B = 0']
    assert [line.split()[1] for line in lines[len(mm.STATE):]] == [f'{name}_B' for name in mm.AUTOMATIC_STATE]
    # ... and what is left of the time in which the windows have just opened, which 'rule' sets when they open, for the
    # decision 5
    assert ('elseif mm_just_open_Z > 0.01' in program) == ('mm_just_open' in given) == (rule and cooling)


@pytest.mark.parametrize('load, rule', list(itertools.product((False, True), repeat=2)))
def test_the_opening_holds_the_index_at_its_ventilation_setpoint(load, rule):
    # The index grows as much with the air as with the surfaces, the half with one of them, or twice; and the
    # ventilation setpoint is another
    for weights, offset in itertools.product(((0.15, 0.15), (0.2, 0.1), (0.1, 0.2)), (0.0, 0.1, -0.1)):
        room = _Room(_zone(load, rule), weights, offset=offset)
        # ('default' needs the zone below its cooling setpoint to open the windows; the heat of the people grows then)
        room.air = room.air_at(0.35)
        assert room.step() > 0
        for gains, outdoor in ((300.0, 15.0), (700.0, 15.0), (700.0, 8.0), (400.0, 19.0)):
            room.gains, room.outdoor = gains, outdoor
            found = [room.step() and room.index - offset for _ in range(12)]
            # As the zone needs, and nothing else: there in half an hour
            assert 0 < room.opening < 1 and max(map(abs, found[3:])) < 0.03 and abs(found[-1]) < 0.002, (
                weights, offset, gains, outdoor, found)
        # What the setpoint is as an operative temperature: that with which the zone has that index
        assert room.erl.get('mm_vsp_t_Z') == pytest.approx((room.radiant + room.air_at(offset)) / 2, abs=1e-3)
        # What it needs: the gains and the heat of the surfaces at that air, over what the windows take away of it
        air = room.air_at(offset)
        assert room.opening == pytest.approx((400 + 280 * (25.5 - air)) / (3350 * (air - 19)), rel=0.01)
        assert room.erl.get('AutoFlow_Z') == pytest.approx(3350, rel=0.01)


def test_the_growth_of_the_index_that_is_not_known_does_not_matter_at_the_setpoint():
    # Without occupants before, the thermostat has not said how much the index grows: 0.3 for each kelvin of the
    # operative temperature, and here it is 0.2 or 0.4. The windows hold it at its setpoint all the same, some timesteps
    # later
    for each in (0.1, 0.15, 0.2):
        room = _Room(_zone(rule=True), (each, each))
        assert room.step(occupants=0.0) == 0 and room.erl.get('index_per_k_Z') == 0.3
        found = [room.step(occupants=2.0) and room.index for _ in range(12)]
        assert room.erl.get('index_per_k_Z') == 0.3             # (they have not closed)
        assert max(map(abs, found[:2])) < 0.2 and max(map(abs, found[5:])) < 0.01, (each, found)


def test_when_the_windows_open_and_close():
    def opened(index=0.2, rule=False, state=None, **others):
        # With 1,000 W to remove from an air at 26 °C and surfaces at the same temperature, and 14 °C outdoors
        erl = _zone(rule=rule, **(state or {}))
        found = _timestep(erl, index, **dict(dict(operative=26.0, air=26.0, radiant=26.0, outdoor=14.0, gains=1000.0),
                                             **others))
        opened.reason = erl.get('WinReason_Z') if rule else None
        assert erl.get('AutoOpenPrev_Z') == found and erl.get('AutoOutTPrev_Z') == others.get('outdoor', 14.0)
        # The band of the setpoints, for the growth of the index in the next timestep, if the thermostat has them
        assert erl.get('mm_band_Z') == (HIGH - LOW if not found and others.get('occupants', 2) else 0)
        return found

    # (for more than half an hour, and not measured: the outdoor air was as that of the zone)
    was_open = dict(AutoOpenPrev=0.05, AutoOutTPrev=26.0, mm_just_open=0.0)
    # The ventilation setpoint (0) is 0.2/0.3 K below the zone, and the air has to be 1.33 K cooler
    wanted = 26 - 0.4 / 0.3
    for rule in (False, True):
        assert opened(rule=rule) == pytest.approx((1000 + 450 * 0.4 / 0.3) / (FIRST * (wanted - 14)))
    assert opened.reason == 1
    # 'default': only with its HVAC system off and the index below its cooling setpoint; 'rule', also if it was cooled
    # and is beyond it
    assert not opened(cooling=500.0) and not opened(heating=500.0) and not opened(0.4)
    assert opened(cooling=500.0, rule=True) and opened(0.4, cooling=500.0, rule=True)
    assert not opened(heating=500.0, rule=True) and opened.reason == 6
    # Both: not at the ventilation setpoint nor below it, unless they were open and the zone needs them; nor for less
    # than 0.3 %
    for rule in (False, True):
        for index in (0.0, -0.1):
            assert not opened(index, rule) and (not rule or opened.reason == 3)
            assert opened(index, rule, was_open)
            assert not opened(index, rule, was_open, gains=-1000.0)
        needed = FIRST * (wanted - 14) * 0.003 - 450 * 0.4 / 0.3
        assert opened(rule=rule, gains=needed + 1) == pytest.approx(0.003, abs=1e-4)
        assert not opened(rule=rule, gains=needed - 1)
        # Nobody in the zone, the design days and an input of 0; the limits of the outdoor temperature and of the wind,
        # and an outdoor air warmer than the zone
        for others in (dict(occupants=0.0), dict(design_day=1.0), dict(mode=0.0), dict(minimum_outdoor=14.0),
                       dict(wind=6.0, maximum_wind=5.0), dict(outdoor=30.0)):
            assert not opened(rule=rule, **others), (rule, others)
        # In full, with an outdoor air that the air of the zone would have to reach
        assert opened(rule=rule, outdoor=25.0) == 1
        # The three inputs of the opening factor by the difference between the temperatures say nothing here
        assert opened(rule=rule, minimum_factor=0.0, widest=2.0, narrowest=0.5) == opened()
    # What 'rule' says of the zone with that opening: its cooling setpoint as a temperature is 26.67 °C. With 3,600 W to
    # remove, windows that take 300 W for each kelvin open in full and leave the zone 0.27 K above its ventilation
    # setpoint, 25.33 °C; and with 100 W it would be at 27.6 °C
    calm = dict(AutoOpenPrev=0.05, AutoOutTPrev=14.0, AutoLeak=0.0, mm_just_open=0.0)
    assert opened(rule=True, state=calm, gains=3000.0, out=-180.0) == 1 and opened.reason == 1
    assert not opened(rule=True, state=calm, gains=3000.0, out=-60.0) and opened.reason == 5
    # ... and below the heating one, 24 °C, they close
    assert not opened(-0.4, rule=True, state=was_open, gains=3000.0) and opened.reason == 4
    assert opened(-0.39, rule=True, state=was_open, gains=3000.0) and opened(-0.45, state=was_open, gains=3000.0)


def test_a_zone_that_nothing_cools():
    # Only the heating counts as the HVAC system on, and the windows open above the cooling setpoint too
    for rule in (False, True):
        warm = dict(operative=27.0, air=27.0, radiant=27.0, outdoor=14.0, gains=1000.0)
        for index in (0.2, 0.4, 1.5):
            assert _timestep(_zone(True, rule, cooling=False), index, cooling=900.0, **warm) > 0
            assert (_timestep(_zone(True, rule), index, cooling=900.0, **warm) > 0) == rule
        assert not _timestep(_zone(True, rule, cooling=False), 0.7, heating=300.0, **warm)
        # The balance does not count what the HVAC system gives while it heats, and counts it while it does not
        heat = [_zone(True, rule, cooling=False) for _ in range(3)]
        for erl, load in zip(heat, (dict(cooling=900.0), {}, dict(heating=300.0))):
            _timestep(erl, 0.2, system=(50.0, 30.0), **load, **warm)
        assert [erl.get('AutoHeat_Z') - heat[2].get('AutoHeat_Z') for erl in heat[:2]] == pytest.approx([80, 80])


def test_the_timesteps_before_the_first_environment():
    # EnergyPlus runs two timesteps of the first day before BeginNewEnvironment, which is when init_mixed_mode runs, and
    # EnergyPlus 26.1 stops there if a program does operations with variables that nothing has set: the program of the
    # zone starts its state itself (see test_auto_opening.py)
    arguments = dict(operative=26.0, outdoor=14.0, radiant=26.0, air=25.5, gains=1000.0)
    for rule in (False, True):
        erl, expected = _zone(rule=rule, **{name: 0.0 for name in mm.AUTOMATIC_STATE}), _zone(rule=rule)
        assert _timestep(erl, 0.2, **arguments) == _timestep(expected, 0.2, **arguments) > 0
        assert {name: erl.get(f'{name}_Z') for name in mm.AUTOMATIC_STATE} == {
            name: expected.get(f'{name}_Z') for name in mm.AUTOMATIC_STATE}


def test_the_windows_that_have_just_opened():
    # The coil keeps the zone at its cooling setpoint, 0.9 K above the ventilation one, and its windows open counting on
    # three times the flow that they have, so in that timestep the zone rises above it. The next one has measured the
    # flow, and what is expected of them says that they stay open: in the ACCIS, whose setpoints are 2 or 3 K from the
    # ventilation one, what the zone is at would close them, and here they would take turns with the coil
    room = _Room(_zone(rule=True), (0.215, 0.215), gains=600.0, changes=40.0, radiant=26.5)
    room.air = room.air_at(0.39)
    found = [(room.step(cooling=900.0), room.index)]
    found += [(room.step(cooling=0.0), room.index) for _ in range(8)]
    openings, indices = zip(*found)
    assert 0 < openings[0] < 0.06 and 0.45 < indices[0] < 0.7 and all(openings[1:]), found
    assert openings[1] > 2 * openings[0] and min(indices) > -0.3 and max(map(abs, indices[3:])) < 0.05, found

    # They are judged so for half an hour, or in a timestep if it is longer; then, also by what the zone is at. Here it
    # stays above its cooling setpoint, whatever is expected of them
    for step, trusted in ((1 / 6, 3), (1 / 12, 6), (1 / 20, 10), (1 / 60, 30), (1 / 4, 2), (1 / 2, 1), (1, 1)):
        erl, opening, count = _zone(rule=True, step=step), 0.0, 0
        for _ in range(3):
            zone = dict(operative=26.0, air=26.0, radiant=26.0, outdoor=14.0, gains=1000.0, step=step)
            opening = _timestep(erl, 0.5, cooling=900.0, **zone)
            count = 0
            while opening:
                assert erl.get('WinReason_Z') == 1
                count += 1
                opening = _timestep(erl, 0.5, out=-24000 * opening, **zone)
            assert count == 1 + trusted and erl.get('WinReason_Z') == 5, step


def _drifting(case, step):
    """A zone (:class:`_Room`) whose surfaces, gains, windows, infiltration and outdoor air drift for 3000 timesteps:
    the function that takes it through them, with the one that runs each of them, and the values of what it reads by
    chance (the wind, the occupants and the design days)."""
    load, rule, cooling = case
    steps, rng = 3000, np.random.default_rng(20261229 + 4 * load + 2 * rule + cooling)

    def drift(low, high, most):
        return (low + high) / 2 + (high - low) / 2 * np.sin(np.cumsum(rng.uniform(-most, most, steps)))

    drifts = dict(radiant=drift(21.0, 26.5, 0.3), gains=drift(-300.0, 800.0, 0.5), changes=drift(5.0, 150.0, 0.3),
                  outdoor=drift(6.0, 26.0, 0.3), leak=drift(0.0, 2.0, 0.3))
    chance = dict(wind=rng.uniform(0, 6.2, steps), occupants=2.0 * (rng.random(steps) < 0.95),
                  design_day=1.0 * (rng.random(steps) < 0.01))
    room = _Room(_zone(load, rule, cooling, step), weights=(0.18, 0.12), radiant=drifts['radiant'][0], step=step,
                 offset=0.05, minimum_outdoor=10.0, maximum_wind=6.0)

    def go(run):
        for row in range(steps):
            for name, values in drifts.items():
                setattr(room, name, values[row])
            cooled = 900.0 if room.index > 0.3 and rng.random() < 0.5 else 0.0
            # (in some timesteps, the program reads an index below the heating setpoint)
            for name, value in (('index', room.index - 1), ('operative', (room.radiant + room.air) / 2 - 3)):
                room.others.pop(name, None)
                if row % 30 == 0:
                    room.others[name] = value
            room.step(run, cooling=cooled, heating=300.0 if not cooled and rng.random() < 0.05 else 0.0,
                      system=(40.0, 25.0), **{name: values[row] for name, values in chance.items()})

    return go, chance


@pytest.mark.parametrize('load, rule, cooling', CASES)
def test_it_is_that_of_the_accis(load, rule, cooling):
    # The program in 3000 timesteps in a row against those of a zone of the ACCIS whose setpoint temperatures are those
    # to which it turns the setpoints of its index
    apply = wr.automatic_rule_program_lines if rule else ao.default_program_lines
    accis = erl_of({'Opening': ao.opening_program_lines('Z', load, cooling),
                    'Apply': apply('Z', ['Z_Win'], load, cooling), ao.INIT_PROGRAM: ao.init_program_lines(['Z'])})
    accis.set('ZAV_Z', VOLUME)
    accis.set('ZoneTimeStep', STEP)
    accis.run(ao.INIT_PROGRAM)
    openings, reasons = [], set()

    def run(erl, **values):
        if rule:
            # (without what the ACCIS has not: the windows that have just opened)
            erl.set('mm_just_open_Z', 0.0)
        opening = _timestep(erl, **values)
        for name, value in dict(
                Z_OpT=values['operative'], Z_OutT=values['outdoor'], Z_RadT=values['radiant'], Z_AirEnd=values['air'],
                Z_WindSpeed=values['wind'], Z_CoolCoil=values['cooling'], Z_HeatCoil=values['heating'],
                Z_LoadToSetpoint=values['heating'] - values['cooling'], Z_HeatGains=values['gains'],
                Z_HeatSurf=values['surfaces'], Z_HeatZones=0.0, Z_HeatOut=values['out'],
                Z_HeatSysAir=values['system'][0], Z_HeatSysConv=values['system'][1], Occ_count_Z=values['occupants'],
                roundedAHST=erl.get('mm_low_t_Z'), roundedACST=erl.get('mm_high_t_Z'), VST=erl.get('mm_vsp_t_Z'),
                MinOutTemp=10.0, MaxWindSpeed=6.0, HVACmode=2.0, DesignDay=values['design_day']).items():
            accis.set(name, value)
        accis.run('Opening')
        accis.run('Apply')
        assert opening == accis.get('Z_Win_VentOpenFact')
        assert all(erl.get(f'{name}_Z') == accis.get(f'{name}_Z') for name in (
            *ao.STATE, 'AutoOpening', 'AutoHeat', 'AutoFull', *(['WinReason', 'OpTIfOpen'] if rule else [])))
        openings.append(opening)
        if rule:
            reasons.add(erl.get('WinReason_Z'))
        return opening

    _drifting((load, rule, cooling), STEP)[0](run)
    opening = np.array(openings)
    assert (opening == 1).sum() > 5 and ((opening > 0) & (opening < 1)).sum() > 100 and (opening == 0).sum() > 300
    assert reasons == ({0, 1, 2, 3, 4, 5, 6} - (set() if cooling else {5}) if rule else set())


@pytest.mark.parametrize('load, rule, cooling', CASES)
def test_check_2_expects_what_the_program_gives(load, rule, cooling):
    # What check 2 of verify_accim_simulation expects from what the program reports in 3000 timesteps in a row (of 10
    # minutes, or of 3 with the load to the setpoints)
    from accim.utils.verification import (_automatic_opening, _just_open, _pmv_mixed_mode_opening,
                                          _pmv_setpoint_temperatures)

    step = 1 / 20 if load else STEP
    kept = {name: [] for name in ('index', 'operative', 'outdoor', 'radiant', 'cooling', 'heating', 'thermostat')}
    reported = {'opening': 'vent_open_factor', 'automatic': 'AutoOpening', 'heat': 'AutoHeat', 'full': 'AutoFull',
                'low_temperature': 'mm_low_t', 'high_temperature': 'mm_high_t', 'ventilation_temperature': 'mm_vsp_t',
                'growth': 'index_per_k', **({'if_open': 'OpTIfOpen', 'reasons': 'WinReason'} if rule else {})}
    found = {name: [] for name in reported}

    def run(erl, **values):
        opening = _timestep(erl, **values)
        for name, own in kept.items():
            own.append(values[name])
        for name, variable in reported.items():
            found[name].append(erl.get(f'{variable}_Z'))
        return opening

    go, chance = _drifting((load, rule, cooling), step)
    go(run)
    found = {name: np.array(values) for name, values in found.items()}
    opening, count = found['opening'], len(found['opening'])
    given = {name: np.array(values) for name, values in kept.items() if name != 'thermostat'}
    cooling_rate, heating_rate = given.pop('cooling'), given.pop('heating')
    # The thermostat that the outputs have is that of each timestep, which the program of the next one reads
    thermostat = [np.r_[[pair[side] for pair in kept['thermostat'][1:]], np.nan] for side in (0, 1)]
    # An environment begins with the windows open, whose state the warm-up days left
    first = 1000 + int(np.flatnonzero((opening[1000:-1] > 0) & (opening[1001:] > 0))[0])
    starts = np.arange(count) == first
    values = dict(
        given, low=np.full(count, LOW), high=np.full(count, HIGH), wind=chance['wind'],
        design_day=chance['design_day'], occupied=chance['occupants'] * step, cooled=cooling_rate, heated=heating_rate,
        hvac_off=heating_rate == 0 if not cooling else (cooling_rate == 0) & (heating_rate == 0), found=opening,
        thermostat=thermostat, without_cooling=not cooling, was_open=np.r_[False, opening[:-1] > 0],
        just_open=_just_open(opening, starts, step),
        **{name: found[name] for name in reported if name not in ('opening', 'automatic', 'reasons')})
    values['automatic'] = _automatic_opening(
        dict(operative=np.where(starts, np.nan, values['operative']), heat=values['heat'], full=values['full'],
             ventilation_setpoint=values['ventilation_temperature']), values['was_open'])
    np.testing.assert_allclose(values['automatic'][~starts], found['automatic'][~starts], rtol=1e-9, atol=1e-12)
    inputs = dict(mixed_mode=1.0, ventilation_setpoint_offset=0.05, min_outdoor_temp=10.0, max_wind_speed=6.0,
                  opening_factor_max_temp_diff=6.0, opening_factor_min_temp_diff=1.0, min_opening_factor=0.25,
                  mixed_mode_control=float(rule), ventilation_control=4.0)
    expected, setpoint, reasons = _pmv_mixed_mode_opening(values, inputs, starts)
    known = np.isfinite(expected)
    # With 'rule', nor is it known whether they have just opened in the first half an hour of that environment
    assert not known[first] and known[:first].all() and known[first + (11 if load else 4):].all()
    assert known[first + 1] == (not rule)
    np.testing.assert_allclose(expected[known], opening[known], rtol=1e-9, atol=1e-12)
    np.testing.assert_allclose(setpoint, 0.05)
    assert (reasons is None) == (not rule)
    if rule:
        np.testing.assert_array_equal(reasons[known], found['reasons'][known])
    growth, temperatures = _pmv_setpoint_temperatures(values, setpoint, starts)
    measured = np.isfinite(growth)
    np.testing.assert_allclose(growth[measured], found['growth'][measured])
    assert measured.sum() > 200 and np.allclose(growth[measured], 0.36)
    for name, own in temperatures.items():
        # (in a zone that nothing cools, the heating one is that of its thermostat in the previous timestep, which is
        # not known in the first one of the outputs and of each environment)
        said = np.isfinite(own)
        assert set(np.flatnonzero(~said)) == ({0, first} if name == 'low_temperature' and not cooling else set())
        np.testing.assert_allclose(own[said], found[name][said])
    # ... which a model with the other ventilation control, or with another limit, does not fit
    for changed in (dict(ventilation_control=2.0), dict(min_outdoor_temp=16.0)):
        others = _pmv_mixed_mode_opening(dict(values, air=2 * values['operative'] - values['radiant']),
                                         {**inputs, **changed}, starts)[0]
        assert (np.nan_to_num(np.abs(others - opening)) > 0.01).sum() > 10, changed


# The models -----------------------------------------------------------------------------------------------------------

def _assert_zone(building, zone, automatic, rule=False, load=False, cooling=True, index='aPMV'):
    """That a zone has the program, the sensors, the volume, the variables and the outputs of its ventilation control
    and of its mode, and nothing of the others."""
    program = _programs(building)[f'apply_mixed_mode_{zone}']
    windows = [line.split()[1] for line in program if line.startswith('set VentOpenFact_')]
    assert windows and program == mm.program_lines(index, zone, windows, load=load, rule=rule, cooling=cooling,
                                                   automatic=automatic)
    assert mm.program_without_cooling(building, zone) == (not cooling)
    inputs = mm.mixed_mode_zones(building)[zone]
    assert inputs.get('ventilation_control') == (4 if automatic else None)
    sensors = {str(sensor.Name): (str(sensor.OutputVariable_or_OutputMeter_Index_Key_Name),
                                  str(sensor.OutputVariable_or_OutputMeter_Name))
               for sensor in building.idfobjects['EnergyManagementSystem:Sensor']}
    key = sensors[f'OpT_{zone}'][0]
    own = mm._AUTOMATIC_SENSORS if automatic else mm._RULE_SENSORS if rule else {}
    assert {name: value for name, value in sensors.items()
            if name in {f'{name}_{zone}' for name in {**mm._AUTOMATIC_SENSORS, **mm._RULE_SENSORS}}} == {
                f'{name}_{zone}': (key, variable) for name, variable in own.items()}
    volumes = [(str(volume.Name), str(volume.Internal_Data_Index_Key_Name), str(volume.Internal_Data_Type))
               for volume in building.idfobjects['EnergyManagementSystem:InternalVariable']
               if str(volume.Name).endswith(f'_{zone}')]
    assert volumes == ([(f'mm_air_volume_{zone}', key, 'Zone Air Volume')] if automatic else [])
    every, expected = set(), set(mm.zone_outputs(index, load, rule, automatic))
    for case in itertools.product((False, True), repeat=3):
        every |= set(mm.zone_outputs(index, *case))
    outputs = {str(output.Name): str(output.EMS_Variable_Name)
               for output in building.idfobjects['EnergyManagementSystem:OutputVariable']}
    assert {name for name in every if f'{name}_{zone}' in outputs} == expected
    requested = {(str(output.Variable_Name), str(output.Reporting_Frequency).lower())
                 for output in building.idfobjects['Output:Variable']}
    declared = [str(name) for variable in building.idfobjects['EnergyManagementSystem:GlobalVariable']
                for name in variable.fieldvalues[1:]]
    assert len(declared) == len(set(declared))
    state = {*mm.AUTOMATIC_STATE, *(['mm_just_open'] if rule and cooling else [])} if automatic else (
        mm.STATE if rule else ())
    assert {name for name in {*mm.STATE, *mm.AUTOMATIC_STATE, 'mm_just_open'}
            if f'{name}_{zone}' in declared} == set(state)
    init = _programs(building).get(mm.INIT_PROGRAM, [])
    assert [line for line in init if line.split()[1].endswith(f'_{zone}')] == (
        mm.init_program_lines([zone], [zone] if automatic else []) if automatic or rule else [])
    return requested


def test_the_models_without_it_are_those_of_before(tmp_path):
    # (their texts are those of the golden master, tests/core/golden_master: s10 and s11)
    plain = _mixed_mode_model(tmp_path / 'a', mixed_mode=True, mixed_mode_control={'Block1:Zone1': 'rule'})
    explicit = _mixed_mode_model(tmp_path / 'b', mixed_mode=True, mixed_mode_control={'Block1:Zone1': 'rule'},
                                 ventilation_control=2)
    assert _objects(plain) == _objects(explicit)
    _assert_zone(plain, ZONES[0], False, rule=True)
    _assert_zone(plain, ZONES[1], False)
    names = [name for key, objects in _objects(plain).items() for fields in objects for name in fields]
    assert not [name for name in names if re.search(r'ventilation_control|Auto(Open|Heat|Flow)|mm_air_volume', name)]


@pytest.mark.parametrize('apply, index', [('apply_apmv_setpoints', 'aPMV'), ('apply_epmv_setpoints', 'ePMV'),
                                          ('apply_pmv_setpoints', 'PMV')])
def test_the_model_with_the_automatic_opening(tmp_path, apply, index):
    # In both zones, with a mode in each one; at hourly frequency too, at which its outputs are not requested
    building = _mixed_mode_model(tmp_path, apply, mixed_mode=True, mixed_mode_control={'Block1:Zone1': 'rule'},
                                 **AUTOMATIC)
    requested = _assert_zone(building, ZONES[0], True, rule=True, index=index)
    _assert_zone(building, ZONES[1], True, index=index)
    assert _programs(building)[mm.INIT_PROGRAM] == mm.init_program_lines(mm.mixed_mode_zones(building), ZONES)
    managers = {str(manager.Name): str(manager.EnergyPlus_Model_Calling_Point)
                for manager in building.idfobjects['EnergyManagementSystem:ProgramCallingManager']}
    assert managers[mm.INIT_PROGRAM] == 'BeginNewEnvironment'
    for output in (*mm.AUTOMATIC_OUTPUTS, 'Window Decision', 'Operative Temperature with the Windows Open'):
        assert [frequency for name, frequency in requested if name == f'{output}_{ZONES[0]}'] == ['timestep']
    if index != 'aPMV':
        return
    # A second call with the same arguments requests them at that frequency only
    from accim.sim import apmv

    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.apply_apmv_setpoints(building, output_frequencies=['timestep', 'hourly'], verbose=False, mixed_mode=True,
                                  mixed_mode_control={'Block1:Zone1': 'rule'}, **AUTOMATIC)
    requested = _assert_zone(building, ZONES[0], True, rule=True)
    for output in (*mm.AUTOMATIC_OUTPUTS, 'Window Decision', 'Operative Temperature with the Windows Open'):
        assert [frequency for name, frequency in requested if name == f'{output}_{ZONES[0]}'] == ['timestep']
    assert (f'Window Opening Factor_{ZONES[0]}', 'hourly') in requested


def test_the_programs_of_the_model_run_in_the_interpreter(tmp_path):
    building = _mixed_mode_model(tmp_path, mixed_mode=True, **AUTOMATIC)
    erl, called = _erl(building)
    values = {'DayOfYear': 200, 'ZoneTimeStep': STEP, 'DesignDay': 0}
    for zone in ZONES:
        values.update({f'{name}_{zone}': value for name, value in dict(
            PMV=0.2, People_Occupant_Count=2.0, OpT=25.0, OutT=17.0, WindSpeed=2.0, CoolCoil=0.0, HeatCoil=0.0,
            RadT=25.0, AirEnd=25.0, HeatGains=600.0, HeatSurf=0.0, HeatZones=0.0, HeatOut=0.0, HeatSysAir=0.0,
            HeatSysConv=0.0, ThermostatHeating=22.0, ThermostatCooling=27.0, mm_air_volume=150.0).items()})
    for variable, value in values.items():
        erl.set(variable, value)
    erl.run(mm.INIT_PROGRAM)
    for program in called:
        erl.run(program)
    # The PMV of 0.2 is an aPMV of 0.189, 0.63 K above the ventilation setpoint, with 0.3 for each kelvin: the air has
    # to be 1.26 K cooler
    apmv = 0.2 / (1 + 0.293 * 0.2)
    wanted = 25 - 2 * apmv / 0.3
    opening = (600 + 4.5 * 150 * (25 - wanted)) / (3 * 13.4 * 150 * (wanted - 17))
    for zone in ZONES:
        assert erl.get(f'vent_open_factor_{zone}') == pytest.approx(opening)
        assert erl.get(f'mm_vsp_t_{zone}') == pytest.approx(25 - apmv / 0.3)
        assert (erl.get(f'PMV_H_SP_act_{zone}'), erl.get(f'Air_C_SP_act_{zone}')) == (-100, 100)
        for window in [w for w in erl.actuators if w.startswith('VENTOPENFACT_') and zone.upper() in w]:
            assert erl.get(window) == pytest.approx(opening)


def test_it_is_given_changed_and_taken_away(tmp_path):
    both = {'default': _mixed_mode_model(tmp_path / 'a', mixed_mode=True, max_wind_speed=9),
            'rule': _mixed_mode_model(tmp_path / 'b', mixed_mode=True, max_wind_speed=9, mixed_mode_control='rule')}
    given = {mode: _mixed_mode_model(tmp_path / f'c{mode}', mixed_mode=True, max_wind_speed=9, mixed_mode_control=mode,
                                     **AUTOMATIC) for mode in both}
    # From each one to each one, with a second call and with the function of the parametric module: the model is that
    # which had it from the beginning
    building = _mixed_mode_model(tmp_path / 'd', mixed_mode=True)
    for mode, automatic in (('default', True), ('rule', True), ('rule', False), ('rule', True), ('default', True),
                            ('default', False), ('rule', True), ('default', False)):
        expected = _sorted_objects((given if automatic else both)[mode])
        mm.add_mixed_mode(building, mixed_mode_control=mode, max_wind_speed=9, verbose=False,
                          **(AUTOMATIC if automatic else {}))
        assert _sorted_objects(building) == expected, (mode, automatic)
        for zone in ZONES:
            _assert_zone(building, zone, automatic, rule=mode == 'rule')
    for changed, mode, automatic in ((AUTOMATIC, 'default', True), (dict(mixed_mode_control=1), 'rule', True),
                                     (dict(ventilation_control=2), 'rule', False), (AUTOMATIC, 'rule', True),
                                     (dict(mixed_mode_control=0, ventilation_control=2), 'default', False)):
        mm.set_mixed_mode_inputs(building, **changed)
        assert _sorted_objects(building) == _sorted_objects((given if automatic else both)[mode]), changed
    # The other arguments keep it, and None too
    mm.set_mixed_mode_inputs(building, **AUTOMATIC)
    mm.set_mixed_mode_inputs(building, min_outdoor_temp=12, ventilation_control=None)
    for zone in ZONES:
        _assert_zone(building, zone, True)
        assert mm.mixed_mode_zones(building)[zone]['min_outdoor_temp'] == 12
    before = _objects(building)
    for wrong in (3, 'automatic'):
        with pytest.raises(ValueError, match='ventilation_control must be 2'):
            mm.set_mixed_mode_inputs(building, ventilation_control=wrong)
    assert _objects(building) == before

    # By zone: one with it and the other with 'rule' and without it; then the other way round
    one = _mixed_mode_model(tmp_path / 'e', mixed_mode=True, ventilation_control={'Block1:Zone1': 4},
                            mixed_mode_control={'Block1:Zone2': 'rule'})
    _assert_zone(one, ZONES[0], True)
    _assert_zone(one, ZONES[1], False, rule=True)
    assert _programs(one)[mm.INIT_PROGRAM] == mm.init_program_lines(mm.mixed_mode_zones(one), ZONES[:1])
    mm.add_mixed_mode(one, ventilation_control={'Block1:Zone2': 4}, verbose=False)
    _assert_zone(one, ZONES[0], False)
    _assert_zone(one, ZONES[1], True)
    assert _programs(one)[mm.INIT_PROGRAM] == mm.init_program_lines(ZONES[1:], ZONES[1:])
    # The setpoints applied again without mixed_mode leave it; and without a zone with it nor with 'rule', no state
    from accim.sim import apmv

    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.apply_apmv_setpoints(one, output_frequencies=['timestep'], verbose=False)
    _assert_zone(one, ZONES[1], True)
    mm.set_mixed_mode_inputs(one, ventilation_control=2)
    assert mm.INIT_PROGRAM not in _programs(one)


def test_what_other_programs_read_stays(tmp_path):
    building = _mixed_mode_model(tmp_path, mixed_mode=True, **AUTOMATIC)
    building.newidfobject('EnergyManagementSystem:Program', Name='Own',
                          Program_Line_1=f'set OwnValue = HeatOut_{ZONES[0]}*mm_air_volume_{ZONES[0]}')
    mm.add_mixed_mode(building, verbose=False)
    sensors = _names(building, 'EnergyManagementSystem:Sensor')
    assert [name for name in sensors if name.startswith('Heat') and 'Coil' not in name] == [f'HeatOut_{ZONES[0]}']
    assert _names(building, 'EnergyManagementSystem:InternalVariable') == [f'mm_air_volume_{ZONES[0]}']


def test_with_the_load_to_the_setpoints_and_a_model_that_cannot_have_it(tmp_path):
    from accim.sim import apmv

    building = _mixed_mode_model(tmp_path / 'a')
    mm.add_mixed_mode(building, hvac_sensors='load', verbose=False, mixed_mode_control={'Block1:Zone2': 'rule'},
                      **AUTOMATIC)
    _assert_zone(building, ZONES[0], True, load=True)
    _assert_zone(building, ZONES[1], True, rule=True, load=True)
    # Nothing changes with a value that is not valid, nor without mixed_mode
    building = _mixed_mode_model(tmp_path / 'b')
    before = _objects(building)
    for arguments, message in ((dict(ventilation_control=4), 'ventilation_control=4 needs mixed_mode=True'),
                               (dict(mixed_mode=True, ventilation_control=0), 'ventilation_control must be 2'),
                               (dict(mixed_mode=True, ventilation_control={'Block1:Zone2': 3}),
                                r"\(zone 'Block1:Zone2'\), not 3")):
        with pytest.raises(ValueError, match=message):
            apmv.apply_apmv_setpoints(building, verbose=False, **arguments)
        assert _objects(building) == before


@needs_inputs
def test_the_model_with_zones_that_nothing_cools(tmp_path):
    # The model with electric radiators, with an ideal loads air system in a zone (see test_zones_without_cooling.py)
    from accim.sim import apmv

    building = _model(tmp_path, 'exrad')
    _give_ideal_loads(building, KEYS[1])
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.set_pmv_input_parameters(building, clothing_insulation=0.6, activity_level=120, air_velocity=0.1,
                                      verbose=False)
        apmv.apply_pmv_setpoints(building, output_frequencies=['timestep'], mixed_mode=True, verbose=False, **AUTOMATIC)
    for mode in ('default', 'rule'):
        mm.set_mixed_mode_inputs(building, mixed_mode_control=mode)
        for zone in ZONES:
            _assert_zone(building, zone, True, rule=mode == 'rule', load=True, cooling=zone == ZONES[1], index='PMV')


def test_the_names_of_the_zones_that_begin_with_a_digit(tmp_path):
    # The names of the EMS objects of this mixed mode end with that of the zone, so it can begin with a digit; those of
    # the ACCIS, whose lines these are, begin with it
    for rule, automatic in itertools.product((False, True), repeat=2):
        lines = [*mm.program_lines('aPMV', '2F_Office', WINDOWS, rule=rule, automatic=automatic),
                 *mm.init_program_lines(['2F_Office'], ['2F_Office'] if automatic else [])]
        assert not [word for line in lines for word in re.findall(r'[\w.]+', line)
                    if word[0].isdigit() and not re.fullmatch(r'\d+(\.\d+)?', word)]


# EnergyPlus -----------------------------------------------------------------------------------------------------------

def _assert_held(results, zone, index='aPMV'):
    """That the windows of a zone, while they are open a part of what they can, hold its index at its ventilation
    setpoint, and that it is not much below it in any timestep, that in which they open included."""
    # (the EMS reads the index of a timestep in the next one)
    opening = _column(results, f'Window Opening Factor_{zone}')
    away = _column(results, f'EMS:{index}_{zone} ').shift(-1) - _column(results, f'{index} Ventilation Setpoint_{zone}')
    was_open = opening.shift(1, fill_value=0) > 0
    part = away[(opening > 0) & (opening < 1) & was_open].dropna()
    assert len(part) > 60 and part.abs().mean() < 0.07 and part.abs().max() < 0.35, (zone, part.describe())
    first = away[(opening > 0) & ~was_open]
    assert len(first) and away[opening > 0].min() > -0.25, (zone, first.describe())
    return opening


@needs_energyplus
def test_the_automatic_opening_in_energyplus(tmp_path, capsys):
    # The sample model in Seville, 10 to 13 April, with 'default' in a zone and 'rule' in the other: the windows hold
    # the index of the zones at its ventilation setpoint, with neither heating nor cooling, and verify_accim_simulation,
    # which calculates the opening of every timestep, finds no mismatch
    from accim.utils.verification import verify_accim_simulation

    building = _mixed_mode_model(tmp_path, mixed_mode=True, mixed_mode_control={'Block1:Zone2': 'rule'}, **AUTOMATIC)
    results, model = _simulate(tmp_path, building, (4, 10), (4, 13))
    assert '** Severe' not in (tmp_path / 'ems' / 'run.err').read_text(errors='replace')
    for zone in ZONES:
        key = zone.replace('_', ':').upper()
        opening = _assert_held(results, zone)
        windows = [column for column in results if column.upper().startswith(key) and 'Opening Factor' in column]
        assert len(windows) == 3 and all(np.allclose(results[window], opening) for window in windows)
        cooling = _column(results, f'{key} VRF INDOOR UNIT DX COOLING COIL', 'Cooling Coil Total Cooling Rate')
        heating = _column(results, f'{key} VRF INDOOR UNIT DX HEATING COIL', 'Heating Coil Heating Rate')
        assert not ((opening > 0) & ((cooling > 0) | (heating > 0))).any()
    capsys.readouterr()
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        found = verify_accim_simulation(str(tmp_path / 'ems' / 'run.eso'), str(model),
                                        eplus_install_dir=str(_energyplus_with_api('25.1')),
                                        calculation_tolerance=1e-6)
    output = capsys.readouterr().out
    assert found.empty and found.attrs['compared'] and not found.attrs['not_checked'], output
    for zone in ZONES:
        for check in ('Check2_AutomaticOpening', 'Check2_SetpointTemperatures', 'Check2_IndexGrowth'):
            [line] = [line for line in output.splitlines() if line.startswith(f"  '{zone}' {check}")][:1]
            assert re.search(r': 0 mismatch\(es\) in [1-9]\d+ timesteps', line), line


@needs_energyplus
def test_the_automatic_opening_of_natural_ventilation_objects_with_both_backends(tmp_path):
    # The residential model of the golden master, whose windows are natural ventilation objects, which the EMS opens
    # with a schedule of each zone, without an AirflowNetwork: the heat that the outdoor air takes away is that of the
    # zone, whatever brings it in. With the ePMV, the load to the setpoints of the thermostats, 'rule' in a floor and
    # 'default' in the other, 19 to 21 April; the programs run through the Python API of EnergyPlus give the same
    # results, digit by digit
    from accim.sim import apmv
    from accim.sim.accis import load_idf
    from accim.utils.verification import verify_accim_simulation

    from .golden_master import runner

    zones = [f'Floor_{floor}_Residential_Living_Occupants' for floor in (1, 2)]

    def building(folder):
        folder.mkdir(parents=True, exist_ok=True)
        model = load_idf(str(runner.copy_input_model('osmresschvent', folder)))
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            apmv.add_vrf_system(model, verbose=False)
            apmv.set_pmv_input_parameters(model, clothing_insulation=0.6, activity_level=120, air_velocity=0.1,
                                          work_efficiency=0, verbose=False)
            apmv.apply_epmv_setpoints(model, output_frequencies=['timestep'], verbose=False, **pmv_tests.WIDE)
            mm.add_mixed_mode(model, hvac_sensors='load', verbose=False,
                              mixed_mode_control={'Floor_1 Residential Living Occupants': 'rule'}, **AUTOMATIC)
        return model

    model = building(tmp_path / 'a')
    for zone, rule in zip(zones, (True, False)):
        _assert_zone(model, zone, True, rule=rule, load=True, index='ePMV')
    results, path = _simulate(tmp_path / 'a', model, (4, 19), (4, 21))
    assert '** Severe' not in (tmp_path / 'a' / 'ems' / 'run.err').read_text(errors='replace')
    for zone in zones:
        _assert_held(results, zone, 'ePMV')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        found = verify_accim_simulation(str(tmp_path / 'a' / 'ems' / 'run.eso'), str(path),
                                        eplus_install_dir=str(_energyplus_with_api('25.1')),
                                        calculation_tolerance=1e-6)
    assert found.empty and found.attrs['compared'] and not found.attrs['not_checked']
    api, _ = _simulate(tmp_path / 'b', building(tmp_path / 'b'), (4, 19), (4, 21), backend='api')
    pd.testing.assert_frame_equal(api, results, check_exact=True)
