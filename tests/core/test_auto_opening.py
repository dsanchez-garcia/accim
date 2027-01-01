"""Tests of the automatic opening of the windows in mixed mode (``ventilation_control=4``,
:mod:`accim.sim.ems.auto_opening`, which the author asked for on 2026-12-28): its lines in the Erl interpreter of accim,
in a zone whose air follows the balance with which they calculate, and condition by condition with
``mixed_mode_control`` 'default' and 'rule'; the models that ``modify_accis`` and ``AddAccis`` write; check 2 of
``verify_accim_simulation`` against the programs; and, with EnergyPlus, that the windows hold the zones at their
ventilation setpoint."""
import itertools
import lzma
import re
import shutil
import warnings
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from accim.sim.ems import auto_opening as ao
from accim.sim.ems import hvac_off as off
from accim.sim.ems import mixed_mode_control as mmc
from accim.sim.ems import program_lines as pl
from accim.sim.ems import window_rule as wr

from ._mixed_mode import ACST, AHST, REPO, STEP, VST, erl_of, programs_of, run_timestep, zone_programs
from .test_comfort_hooks import SAMPLE_IDF, ZONES, _model, needs_energyplus, needs_idd
from .test_mixed_mode_control import ARGUMENTS, RULE, _names, _save, _values, _windows

AUTOMATIC = dict(ventilation_control=4)
#: What the programs of each mode leave with the windows open (55 and -55 °C are those that ApplyAST_<zone> had left),
#: and with them closed: the setpoints and the hours of ventilation
OPENED = {'default': (55.0, -55.0, STEP), 'rule': (100.0, -100.0, STEP)}
CLOSED = (ACST, AHST, 0.0)


# The programs -------------------------------------------------------------------------------------------------------

#: The volume of the zone of these tests, m³
VOLUME = 100.0
#: The flow of its windows open in full that the first opening counts on: 3 times 40 air changes per hour, W/K
FIRST = 3 * 13.4 * VOLUME


def _zone(mode='default', existing_hvac=False, windows=('Z_Win',), steps=6, cooling=True, **state):
    """The interpreter of the programs of a zone 'Z' with the automatic opening and one of the modes, with the state of
    InitAutoOpening, or ``state``, and ``steps`` timesteps per hour."""
    apply = wr.automatic_rule_program_lines if mode == 'rule' else ao.default_program_lines
    erl = erl_of({'Opening': ao.opening_program_lines('Z', existing_hvac, cooling),
                  'Apply': apply('Z', windows, existing_hvac, cooling),
                  ao.INIT_PROGRAM: ao.init_program_lines(['Z'])})
    erl.windows = windows
    erl.set('ZAV_Z', VOLUME)
    erl.set('ZoneTimeStep', 1 / steps)
    erl.run(ao.INIT_PROGRAM)
    for name, value in state.items():
        erl.set(f'{name}_Z', value)
    return erl


def _timestep(erl, operative, outdoor, radiant, air, gains=0.0, surfaces=0.0, zones=0.0, out=0.0, system=(0.0, 0.0),
              cooling=0.0, heating=0.0, occupants=2.0, wind=3.0, mode=2.0, design_day=0.0, middle=VST, high=ACST):
    """Run the programs for a timestep, after programs of accim that left 55 and -55 °C, 9 hours of ventilation and an
    opening factor of 9: the setpoints and the hours of ventilation of the zone, and the opening of its windows.

    ``gains``, ``surfaces``, ``zones``, ``out`` and ``system`` are the heat (W) that the air got from the people and the
    equipment, from its surfaces, from the other zones, from the outdoor air and from the HVAC system (with its air, and
    by convection) at the end of the previous timestep, at the air temperature ``air``."""
    values = dict(Z_OpT=operative, Z_OutT=outdoor, Z_RadT=radiant, Z_AirEnd=air, Z_WindSpeed=wind, Z_CoolCoil=cooling,
                  Z_HeatCoil=heating, Z_LoadToSetpoint=heating - cooling, Z_HeatGains=gains, Z_HeatSurf=surfaces,
                  Z_HeatZones=zones, Z_HeatOut=out, Z_HeatSysAir=system[0], Z_HeatSysConv=system[1],
                  Occ_count_Z=occupants, roundedACST=high, roundedAHST=AHST,
                  VST=middle, MinOutTemp=10.0, MaxWindSpeed=10.0, HVACmode=mode, DesignDay=design_day,
                  ZoneTimeStep=STEP, ACST_Act_Z=55.0, AHST_Act_Z=-55.0, VentHours_Z=9.0,
                  **{f'{window}_VentOpenFact': 9.0 for window in erl.windows})
    for name, value in values.items():
        erl.set(name, value)
    erl.run('Opening')
    erl.run('Apply')
    openings = {erl.get(f'{window}_VentOpenFact') for window in erl.windows}
    assert len(openings) == 1               # the same in all the windows of the zone
    return tuple(erl.get(name) for name in ('ACST_Act_Z', 'AHST_Act_Z', 'VentHours_Z')), openings.pop()


class _Room:
    """A zone whose air follows its heat balance: the heat of its surfaces (``film``, W/(K·m³), which the programs do
    not know), its gains (W), that of the outdoor air with its windows open (``changes``, air changes per hour in full)
    and of its infiltration (``leak``, air changes per hour), and what the air itself stores, with ``steps`` timesteps
    per hour."""

    def __init__(self, erl, film=2.8, gains=800.0, changes=100.0, radiant=26.5, outdoor=15.0, steps=6, leak=0.0,
                 area=float):
        # (area: the part of the area of the windows that each opening factor opens, the same by default)
        self.area = area
        self.erl, self.film, self.gains, self.radiant, self.outdoor = erl, film, gains, radiant, outdoor
        self.changes, self.steps, self.leak = changes, steps, leak
        # With the windows closed for hours, and the outdoor air of now
        flow = leak * 1206 * VOLUME / 3600
        self.air = (film * VOLUME * radiant + gains + flow * outdoor) / (film * VOLUME + flow)
        self.operative, self.opening = (radiant + self.air) / 2, 0.0
        self.surfaces, self.out = film * VOLUME * (radiant - self.air), flow * (outdoor - self.air)
        erl.set('AutoOutTPrev_Z', outdoor)

    def step(self, **others):
        """Run a timestep: the programs read what there was at the end of the previous one."""
        given, self.opening = _timestep(self.erl, self.operative, self.outdoor, self.radiant, self.air, self.gains,
                                        self.surfaces, 0.0, self.out, **others)
        capacity = 1206 * VOLUME
        flow = (self.changes * self.area(self.opening) + self.leak) * capacity / 3600
        film, stored = self.film * VOLUME, capacity * self.steps / 3600
        self.air = ((film * self.radiant + self.gains + flow * self.outdoor + stored * self.air)
                    / (film + flow + stored))
        self.surfaces, self.out = film * (self.radiant - self.air), flow * (self.outdoor - self.air)
        self.operative = (self.radiant + self.air) / 2
        return self.opening


def test_the_lines():
    windows = ['A', 'B']
    programs = [ao.opening_program_lines('Z'), ao.opening_program_lines('Z', existing_hvac=True)]
    for lines in (ao.default_program_lines, wr.automatic_rule_program_lines):
        programs += [lines('Z', windows), lines('Z', windows, existing_hvac=True)]
        # All the windows of the zone get the opening, or none does
        assert [line for line in programs[-1] if 'VentOpenFact' in line] == [
            'set A_VentOpenFact = AutoOpening_Z', 'set B_VentOpenFact = AutoOpening_Z',
            'set A_VentOpenFact = 0', 'set B_VentOpenFact = 0']
    for lines in programs:
        # They act in HVAC mode 2, and EnergyPlus allows five levels of nested IF blocks
        assert lines[0] == 'if HVACmode == 2' and lines[-1] == 'endif'
        depth = most = 0
        for line in lines:
            word = line.split()[0].lower()
            depth += (word == 'if') - (word == 'endif')
            most = max(most, depth)
        assert depth == 0 and most <= 5
    # With the existing HVAC systems, they read the load to the setpoints of the thermostat and not the coils
    for lines in programs[1::2]:
        assert not any('Coil' in line for line in lines) and any('Z_LoadToSetpoint' in line for line in lines)
    # What they read of each zone is what accim gives them: the sensors, and those that every zone has
    read = {word for lines in programs for line in lines for word in re.findall(r'\bZ_\w+', line)}
    assert {name[2:] for name in read} == {*ao.SENSORS, 'OpT', 'OutT', 'WindSpeed', 'CoolCoil', 'HeatCoil',
                                           'LoadToSetpoint'}
    assert ao.init_program_lines(['Z']) == [
        'set AutoFlow_Z = 40.2*ZAV_Z', 'set AutoMost_Z = 0', 'set AutoUsual_Z = 13.4*ZAV_Z',
        'set AutoShut_Z = 0', 'set AutoLeak_Z = 0', 'set AutoOpenPrev_Z = 0', 'set AutoOutTPrev_Z = 0',
        'set AutoPerK_Z = (2.5 + 2*(@Min 1 (1/(6*ZoneTimeStep))))*ZAV_Z']
    # 40 air changes per hour: 1206 J/(K·m³) of air each. The first opening counts on 3 times that
    assert ao.INITIAL_FLOW == pytest.approx(40 * 1206 / 3600, abs=0.05)
    assert _zone().get('AutoFlow_Z') == pytest.approx(FIRST) == pytest.approx(3 * _zone().get('AutoUsual_Z'))
    # What it takes to bring the air 1 K down: that of its surfaces, and 1206 J/(K·m³) in a timestep, or in 10 minutes
    for steps, expected in ((60, 4.5), (6, 4.5), (4, 2.5 + 2 * 4 / 6), (2, 2.5 + 2 / 3)):
        assert _zone(steps=steps).get('AutoPerK_Z') == pytest.approx(expected * VOLUME)
        assert steps > 6 or (expected - 2.5) == pytest.approx(1206 * steps / 3600, rel=0.01)
    # The condition of the ventilation setpoint is the only line that changes in the programs of accim
    lines = pl.format_lines(pl.SET_VST)
    changed = pl.with_automatic_opening(lines, True)
    assert [(old, new) for old, new in zip(lines, changed) if old != new] == [
        (pl.VST_AT_THE_CENTRE, pl.VST_AT_THE_CENTRE_AUTOMATIC)] and len(lines) == len(changed)
    assert pl.with_automatic_opening(lines, False) == pl.with_automatic_opening(changed, False) == lines


def test_the_opening_is_the_quotient_of_two_heats():
    def run(state=None, radiant=26.0, air=26.0, outdoor=14.0, **heat):
        erl = _zone(**(state or {}))
        opening = _timestep(erl, 26.0, outdoor, radiant, air, **heat)[1]
        run.leak = erl.get('AutoLeak_Z')
        return erl.get('AutoHeat_Z'), erl.get('AutoFull_Z'), opening

    # The surfaces at 26 °C: the air has to be at 24 °C for the zone to be at 25 °C (VST), and it is at 26 °C. To
    # remove: 4.5 W for each kelvin and m³, and what the air gets. The windows, open in full, with 24 - 14 = 10 K: what
    # the first opening counts on
    first = FIRST * 10
    assert run(gains=300.0, surfaces=200.0, zones=-50.0) == pytest.approx((1350.0, first, 1350 / first))
    # ... of what they took away in the previous timestep: 1,200 W with an opening of 0.1 and 24 - 14 = 10 K
    was_open = dict(AutoOpenPrev=0.1, AutoOutTPrev=14.0)
    assert run(was_open, air=24.0, gains=300.0, surfaces=200.0, zones=-50.0, out=-1200.0) == pytest.approx(
        (450.0, 12000.0, 450 / 12000))
    # ... also of its HVAC system (its fan, its own outdoor air), but not what it gave while it heated or cooled
    system = dict(gains=300.0, surfaces=200.0, zones=-50.0, out=-1200.0, system=(80.0, -20.0))
    assert run(was_open, air=24.0, **system) == pytest.approx((510.0, 12000.0, 510 / 12000))
    for rate in ('cooling', 'heating'):
        assert run(was_open, air=24.0, **system, **{rate: 100.0})[:2] == pytest.approx((450.0, 12000.0)), rate
    # ... with the outdoor air of this timestep
    assert run(was_open, air=24.0, outdoor=19.0, gains=450.0, out=-1200.0) == pytest.approx((450.0, 6000.0, 0.075))
    # ... also if the outdoor air was warmer than that of the zone; not with less than 0.5 K between them
    assert run(dict(was_open, AutoOutTPrev=26.0), air=24.0, gains=450.0, out=300.0)[1] == pytest.approx(15000.0)
    assert run(dict(was_open, AutoOutTPrev=24.5), air=24.0, gains=450.0, out=300.0)[1] == pytest.approx(first)
    # At VST, the opening is the last one, multiplied by what the air gets and divided by what it took away
    assert run(was_open, air=24.0, gains=2400.0, out=-1200.0)[2] == pytest.approx(0.1 * 2400 / 1200)

    # Nothing to remove (the air gives heat to its surfaces): closed. More than they take away open in full, or an
    # outdoor air that is not cooler than the air has to be: open in full
    assert run(surfaces=-900.0)[2] == run(surfaces=-1000.0)[2] == 0 and run(surfaces=-400.0)[2] == pytest.approx(
        500 / first)
    assert run(gains=39301.0)[2] == run(gains=50000.0)[2] == 1 and run(gains=39000.0)[2] == pytest.approx(39900 / first)
    assert run(outdoor=24.0)[2] == run(outdoor=25.0)[2] == 1

    # The infiltration: what the outdoor air takes away with the windows closed, here 200 W with 24 - 14 = 10 K. The
    # windows do not have to take it
    assert run(dict(AutoOutTPrev=14.0), air=24.0, gains=650.0, out=-200.0) == pytest.approx((450.0, first, 450 / first))
    assert run.leak == pytest.approx(20.0)
    # ... nor it is of the windows when they open: 1,200 W with an opening of 0.1, 1,000 of them by the windows
    leak = dict(was_open, AutoLeak=20.0)
    assert run(leak, air=24.0, gains=1400.0, out=-1200.0) == pytest.approx((1200.0, 10000.0, 0.12))
    assert run.leak == pytest.approx(20.0)
    # With the most of it infiltration, the flow of the windows stays as it was, here 134 W with that opening, and the
    # rest of the 390 W is the infiltration of the timestep: at VST the opening does not change if what the air gets is
    # what the outdoor air took away
    few = dict(leak, AutoOpenPrev=0.01, AutoFlow=1340.0)
    assert run(few, air=24.0, gains=390.0, out=-390.0) == pytest.approx((134.0, 13400.0, 0.01))
    assert run.leak == 20
    # ... unless that flow would be more than all of it: then the half is of the windows, and that is what they have
    assert run(few, air=24.0, gains=100.0, out=-100.0) == pytest.approx((50.0, 5000.0, 0.01)) and run.leak == 20
    # And with the windows open less than 1 % the flow stays as it was in both cases, since what enters by their cracks
    # is not that of an open one: here 60 W of the 700, and of the 50
    cracks = dict(leak, AutoOpenPrev=0.005, AutoFlow=1200.0)
    for taken in (700.0, 50.0):
        assert run(cracks, air=24.0, gains=taken, out=-taken) == pytest.approx((60.0, 12000.0, 0.005)), taken
        assert run.leak == 20


def test_the_flow_that_the_opening_counts_on():
    # The wind changes the flow of the windows while they are closed, when nothing measures it: each zone remembers the
    # largest one of late, which their opening counts on, and the one to expect, with which 'rule' decides
    erl = _zone('rule')
    usual = FIRST / 3

    def step(opened=None, flow=None, hours=1 / 6, **others):
        # With the windows open so much in the previous timestep and a flow of so many W/K for each unit of opening, for
        # so many hours: the flow that the opening counts on, the largest one and the one to expect
        for _ in range(round(hours * 6)):
            if opened is not None:
                erl.set('AutoOpenPrev_Z', opened)
            _timestep(erl, 26.0, 14.0, 26.0, 24.0, gains=450.0, out=-10.0 * (opened or 0.0) * (flow or 0.0), **others)
        erl.set('AutoOutTPrev_Z', 14.0)
        return tuple(erl.get(f'{name}_Z') for name in ('AutoFlow', 'AutoMost', 'AutoUsual'))

    # Until the first opening of the environment: 40 air changes per hour are the usual ones, and it counts on 3 times
    # that. The first measurement says how large the windows are, 3 times what it finds, unless it was in a calm
    for first, most in ((1200.0, 3600.0), (100.0, usual)):
        erl.run(ao.INIT_PROGRAM)
        for hours in (1 / 6, 5):
            assert step(0.0, hours=hours) == pytest.approx((FIRST, 0, usual))
        # ... and each measurement with the windows open counts for its timestep, of a week
        for _ in range(4):
            most -= (most - first) / 6 / 168
            assert step(0.1, first) == pytest.approx((first, most, first))
    # A larger one is the largest at once. With the windows open less than 1 %, nothing is measured
    assert step(0.02, 6000.0) == pytest.approx((6000.0, 6000.0, 6000.0))
    assert step(0.009, 9000.0) == step(0.009, 3000.0) == pytest.approx((6000.0, 6000.0, 6000.0))
    assert step(0.02, 900.0) == pytest.approx((900.0, 6000 - 5100 / 6 / 168, 900.0))
    # They close: they would open counting on the largest one. For 3 hours the last one is that to expect; then, a third
    # of the largest
    erl.set('AutoMost_Z', 6000.0)
    for hours, expected in ((1 / 6, 900.0), (16 / 6, 900.0), (1 / 6, 2000.0), (48, 2000.0)):
        assert step(0.0, hours=hours) == pytest.approx((6000.0, 6000.0, expected))
    # (the night that the windows are closed does not make the largest one be forgotten: 3 hours of it count)
    assert step(0.1, 1200.0) == pytest.approx((1200.0, 6000 - 4800 * (3 + 1 / 6) / 168, 1200.0))

    # While they are open, the opening does not count on less than a tenth of the largest one: with a wind that takes
    # nothing away they would be open in full when it changed
    for flow in (1200.0, 700.0, 500.0, 0.0):
        found, most, _ = step(0.1, flow)
        counted = flow if flow > 600 else most / 10
        assert found == pytest.approx(flow) and 5850 < most < 6000
        assert erl.get('AutoFull_Z') == pytest.approx(10 * counted) and erl.get('AutoOpening_Z') == pytest.approx(
            450 / (10 * counted)), flow


def test_the_windows_do_not_cool_the_zone_too_much_when_they_open():
    # The windows of a zone, open for a day with a wind that gives little; closed for some hours, in which it rises; and
    # open again. Until the review of 2026-12-28 the opening counted on the last flow that had been measured: they
    # opened in full, and took a house 3.8 K below its ventilation setpoint in a timestep
    def rises(mode, hours, before):
        room = _Room(_zone(mode), changes=100.0, gains=300.0)
        for _ in range(6 * before):
            room.step()
        room.changes = 4.0
        for _ in range(24 * 6):
            room.step()
        assert room.erl.get('AutoFlow_Z') == pytest.approx(4 * 33.5) and room.opening > 0.2
        for _ in range(6 * hours):
            room.step(occupants=0.0)
        assert room.opening == 0 and room.operative > VST + 1
        room.changes = 100.0
        return [room.step() and room.operative - VST for _ in range(6)]

    for mode, hours in itertools.product(('default', 'rule'), (1, 4, 12)):
        found = rises(mode, hours, before=6)
        assert 0 < min(found) and max(found[1:]) < 0.1, (mode, hours, found)
        # ... also if the environment begins with that wind: at worst, 1.5 K below it for a timestep
        found = rises(mode, hours, before=0)
        assert -1.6 < found[0] and max(map(abs, found[1:])) < 0.1, (mode, hours, found)
    # ... and when the wind gives nothing while they are open, and then rises: they were open in full, and the zone was
    # 5 K below VST in the next timestep
    room = _Room(_zone('rule'), changes=40.0, radiant=25.5, gains=250.0, outdoor=11.0)
    for changes, steps in ((40.0, 18), (0.2, 12), (40.0, 6)):
        room.changes = changes
        found = [room.step() and room.operative - VST for _ in range(steps)]
        if changes < 1:
            assert room.opening < 0.2 and 0.8 < found[-1] < 1
    assert -1.5 < min(found) and max(map(abs, found[3:])) < 0.1, found


@pytest.mark.parametrize('band', [0.9, 1.4, 2.9])
@pytest.mark.parametrize('steps', [4, 6, 12])
def test_the_windows_and_the_coil_do_not_take_turns(band, steps):
    # A zone that its coil keeps at its cooling setpoint, with the outdoor air at 15 °C, and that setpoint 0.9 K above
    # the ventilation one (static setpoints 2 K from each other, with their tolerance) or more. The first timestep of
    # the opening counts on three times the flow that the windows have, so the zone goes above the cooling setpoint.
    # Until 2026-12-29 that closed them, with a band of 0.9 K, and the coil and the windows took turns, a timestep each
    high = VST + band
    room = _Room(_zone('rule', steps=steps), changes=40.0, radiant=26.0, steps=steps)
    room.air, room.operative, cooling, openings, found = 2 * high - 26.0, high, 900.0, [], []
    room.surfaces = room.film * VOLUME * (room.radiant - room.air)
    for _ in range(4 * steps):
        openings.append(room.step(cooling=cooling, high=high))
        cooling = 0.0
        if not openings[-1] and room.operative > high:
            # The coil, in the timesteps with the windows closed
            room.air, room.operative, cooling = 2 * high - 26.0, high, 900.0
            room.surfaces = room.film * VOLUME * (room.radiant - room.air)
        found.append(room.operative - VST)
    assert all(openings) and openings[1] > 2 * openings[0], openings
    assert (max(found[:2]) > band) == (band < 1), found
    assert max(map(abs, found[steps:])) < 0.02, found


def test_the_windows_close_when_they_go_on_giving_less_than_the_zone_needs():
    # What the zone is at does not close them, but what is expected of them becomes that: a zone whose windows hold it
    # at its ventilation setpoint, with a cooling one 0.9 K above, and a wind that falls to a fifteenth while the zone
    # gets more heat. The opening counts on a tenth of the largest flow of late, so the windows open less than a half
    high = VST + 0.9
    for gains, more in ((900.0, 1500.0), (2000.0, 1500.0), (900.0, 600.0)):
        room = _Room(_zone('rule'), gains=gains, changes=150.0, radiant=25.5, outdoor=12.0)
        for _ in range(12):
            room.step(high=high)
        assert 0 < room.opening < 0.2 and room.operative == pytest.approx(VST, abs=0.02)
        room.changes, room.gains = 10.0, gains + more
        found = []
        while room.opening and len(found) < 36:
            room.step(high=high)
            found.append((room.opening, room.operative - high))
        openings, above = zip(*found)
        assert room.erl.get('WinReason_Z') == 5 and len(found) <= 4 and max(openings) < 0.5, found
        assert max(above) > 0.9, found
    # If what they give holds the zone below its cooling setpoint, they stay open, and what the EMS expects is what the
    # zone is at
    room = _Room(_zone('rule'), gains=900.0, changes=150.0, radiant=25.5, outdoor=12.0)
    for changes in (150.0, 10.0):
        room.changes = changes
        for _ in range(24):
            room.step()
    assert 0 < room.opening < 0.2 and 1 < room.operative - VST < 2
    assert room.erl.get('OpTIfOpen_Z') == pytest.approx(room.operative, abs=0.01)


@pytest.mark.parametrize('mode', ['default', 'rule'])
@pytest.mark.parametrize('existing_hvac', [False, True])
def test_the_opening_holds_the_zone_at_its_ventilation_setpoint(mode, existing_hvac):
    # The surfaces at 26.5 °C and 800 W of gains: the air at 29.4 °C with the windows closed, and at 23.5 °C for the
    # zone to be at 25 °C (VST)
    room = _Room(_zone(mode, existing_hvac))
    # The first opening counts on 120 air changes per hour in full, and there are 100: it cools a bit less than needed
    assert room.operative > 27.9 and room.step() == pytest.approx(0.0771, abs=1e-3) and 25.3 < room.operative < 25.5
    # From the second timestep on, with what the zone has measured
    assert room.step() == pytest.approx(0.0626, abs=1e-3) and room.operative == pytest.approx(VST, abs=0.03)
    for _ in range(3):
        room.step()
    assert room.operative == pytest.approx(VST, abs=0.001)
    assert room.erl.get('AutoFlow_Z') == pytest.approx(100 * 1206 * VOLUME / 3600)
    # What it needs: the 800 W and those of its surfaces at 23.5 °C, over what the windows take away, 33.5 W/K for each
    # m³
    for outdoor in (15.0, 11.0, 20.0):
        room.outdoor = outdoor
        for _ in range(8):
            room.step()
        assert room.opening == pytest.approx((800 + 280 * 3) / (3350 * (23.5 - outdoor)), rel=1e-3), outdoor
        assert room.operative == pytest.approx(VST, abs=1e-3)
    # With an outdoor air at 23.4 °C or more, the windows open in full do not bring the zone down to VST
    for outdoor in (23.4, 23.5, 24.0):
        room.outdoor = outdoor
        assert room.step() == 1 and VST < room.operative < 25.5, outdoor


#: Curves of an opening of the AirflowNetwork: at each opening factor, its discharge coefficient, width and height; and
#: whether the automatic opening settles with it
CURVES = {
    # Those of DesignBuilder, and of an opening that opens by its height
    'width': ({0: (0.65, 0, 1), 1: (0.65, 1, 1)}, True), 'height': ({0: (0.6, 1, 0), 1: (0.6, 1, 1)}, True),
    # With the discharge coefficient of the example files of EnergyPlus, and with a height that goes from a half to 1
    # (what settles, and what does not, was measured in a year with EnergyPlus: see the module)
    'coefficient': ({0: (0.5, 0, 1), 1: (0.6, 1, 1)}, True), 'half': ({0: (0.65, 0, 0.5), 1: (0.65, 1, 1)}, True),
    'three': ({0: (0.6, 0, 1), 0.5: (0.6, 0.5, 1), 1: (0.6, 1, 1)}, True),
    # EnergyPlus takes the last opening factor as 1, whatever it is, and stops with two equal ones: accim does not
    'last': ({0: (0.6, 0, 1), 0.5: (0.6, 0.5, 1), 0.6: (0.6, 1, 1)}, True),
    'equal': ({0: (0.6, 0, 1), 1: (0.6, 1, 1), '1': (0.6, 1, 1)}, True),
    # A window that does not open, as DesignBuilder writes it: nothing goes through it
    'shut': ({0: (0.65, 0, 0), 1: (0.65, 1e-8, 1)}, True),
    # The area grows with the square of the opening factor, or nearly, and with the cube (the defaults of EnergyPlus)
    'square': ({0: (0.65, 0, 0), 1: (0.65, 1, 1)}, False), 'low': ({0: (0.65, 0, 0.05), 1: (0.65, 1, 1)}, False),
    'third': ({0: (0.65, 0, 0.3), 1: (0.65, 1, 1)}, False),
    'defaults': ({0: ('', '', ''), 1: ('', '', '')}, False),
    # It is open a part at the opening factor 0 (a thousandth does not matter), or closed until the half of it
    'nearly closed': ({0: (0.65, 0.001, 1), 1: (0.65, 1, 1)}, True),
    'never closed': ({0: (0.65, 0.01, 1), 1: (0.65, 1, 1)}, False),
    'late': ({0: (0.6, 0, 1), 0.5: (0.6, 0, 1), 1: (0.6, 1, 1)}, False),
}


def _detailed_opening(name, curve):
    """An AirflowNetwork:MultiZone:Component:DetailedOpening object with a curve of :data:`CURVES`."""
    fields = {'Name': name, 'Number_of_Sets_of_Opening_Factor_Data': len(curve)}
    for n, (factor, values) in enumerate(curve.items(), start=1):
        fields[f'Opening_Factor_{n}'] = factor
        fields.update({f'{field}_for_Opening_Factor_{n}': value for field, value in
                       zip(('Discharge_Coefficient', 'Width_Factor', 'Height_Factor'), values)})
    return SimpleNamespace(**fields)


@pytest.mark.parametrize('curve', CURVES)
def test_the_openings_out_of_proportion(curve):
    # Only those of the windows of the actuators asked for, whatever the capitals of their names
    data, settles = CURVES[curve]
    idf = SimpleNamespace(idfobjects={
        'EnergyManagementSystem:Actuator': [
            SimpleNamespace(Name=f'{window}_VentOpenFact', Actuated_Component_Unique_Name=surface)
            for window, surface in (('A', 'Win A'), ('B', 'Win B'), ('C', 'Win C'), ('D', 'Win D'))],
        'AirflowNetwork:MultiZone:Surface': [
            SimpleNamespace(Surface_Name=surface, Leakage_Component_Name=component)
            for surface, component in (('WIN A', 'Opening 1'), ('Win B', 'OPENING 1'), ('Win C', 'Simple'),
                                       ('Win D', 'Opening 2'))],
        'AirflowNetwork:MultiZone:Component:DetailedOpening': [
            _detailed_opening('Opening 1', data), _detailed_opening('Opening 2', CURVES['square'][0])]})
    assert ao.openings_out_of_proportion(idf, ['A_VentOpenFact', 'b_ventopenfact', 'C_VentOpenFact']) == (
        {} if settles else {'A_VentOpenFact': 'Opening 1', 'b_ventopenfact': 'Opening 1'})


@pytest.mark.parametrize('curve', ['width', 'coefficient', 'half', 'square', 'low'])
def test_the_opening_settles_if_the_area_is_nearly_in_proportion(curve):
    # With each curve, windows that need 80 % of their area to hold the zone at VST: after two hours, the opening factor
    # is always the same, or goes up and down around it
    data, settles = CURVES[curve]

    def area(factor):
        parts = [np.interp(factor, list(data), values) for values in zip(*data.values())]
        return np.prod(parts) / np.prod(data[1])

    room = _Room(_zone('rule'), changes=100 * 0.0576 / 0.8, area=area)
    openings = [room.step() for _ in range(24)][12:]
    swing = max(openings) - min(openings)
    assert area(np.mean(openings)) == pytest.approx(0.8, abs=0.01 if settles else 0.2)
    assert swing < 0.002 if settles else swing > 0.05, openings


@pytest.mark.parametrize('steps', [2, 4, 6, 20, 60])
@pytest.mark.parametrize('film', [1.0, 2.8, 6.0])
def test_it_holds_it_with_other_zones_and_timesteps(steps, film):
    # With surfaces that give less or more heat than the programs count on, windows of 20 to 300 air changes per hour
    # and 2 to 60 timesteps per hour, and gains, wind and an outdoor air that change: once the zone has opened its
    # windows for the first time (three hours), after each change it goes back to VST and stays there, with no swings
    # that last
    for changes in (20.0, 100.0, 300.0):
        room = _Room(_zone('rule', steps=steps), film=film, gains=300.0, changes=changes, steps=steps)
        for new in ({}, dict(gains=900.0), dict(changes=changes * 2), dict(changes=changes / 2), dict(outdoor=12.0),
                    dict(gains=300.0), dict(radiant=27.0), dict(outdoor=18.0)):
            for name, value in new.items():
                setattr(room, name, value)
            away = []
            for _ in range(3 * steps):
                room.step()
                away.append(room.operative - VST)
            if new and room.opening < 1:
                hour, last = np.abs(away[steps:]), np.abs(away[-1])
                assert hour.max() < (0.6 if steps == 2 else 0.5), (changes, new, away)
                assert last < (0.15 if steps == 2 else 0.05), (changes, new, away)


@pytest.mark.parametrize('changes', [6.0, 100.0])
def test_the_infiltration_is_not_of_the_windows(changes):
    # A zone with an air change per hour of infiltration and windows that give few or many, and 18 °C outdoors
    room = _Room(_zone('rule'), changes=changes, leak=1.0, radiant=25.5, outdoor=18.0)
    room.erl.set('AutoOpenPrev_Z', 0.0)

    def steps(needed, number):
        # With the gains for which an opening of ``needed`` holds the zone at VST
        room.gains = (1 + changes * needed) * 1206 * VOLUME / 3600 * (24.5 - 18) - room.film * VOLUME * (25.5 - 24.5)
        return [room.step() for _ in range(number)]

    assert steps(0.5, 12)[-1] == pytest.approx(0.5, rel=0.01)
    assert room.erl.get('AutoLeak_Z') == pytest.approx(33.5) and room.erl.get('AutoFlow_Z') == pytest.approx(
        33.5 * changes, rel=0.01)
    # With openings so small that the most of what enters is infiltration, the zone is at VST and the flow of the
    # windows is still that...
    small = 0.3 / changes
    assert steps(small, 30)[-1] == pytest.approx(small, rel=0.01) and room.operative == pytest.approx(VST, abs=1e-3)
    assert room.erl.get('AutoFlow_Z') == pytest.approx(33.5 * changes, rel=0.02)
    # ... also if the infiltration changes: the difference is not of the windows
    room.leak = 1.1
    assert 0 < steps(small, 30)[-1] < small and room.operative == pytest.approx(VST, abs=1e-3)
    assert room.erl.get('AutoFlow_Z') == pytest.approx(33.5 * changes, rel=0.02)
    # ... and when the zone needs much more, the opening is that at once
    room.leak = 1.0
    assert steps(0.5, 4) == pytest.approx([0.5] * 4, rel=0.1)


def test_when_the_windows_open_and_close():
    def run(operative, state=None, heat=0.0, radiant=26.0, **others):
        # (``heat``: what there is to remove, with the air at the temperature that it has to have)
        erl = _zone('rule', **(state or {}))
        _timestep(erl, operative, 14.0, radiant, 50 - radiant, gains=heat, **others)
        return erl.get('AutoOpening_Z')

    # They do not open at VST nor below it, although there is heat to remove; and they stay open there
    full = FIRST * 10
    assert run(25.0, heat=500.0) == run(24.0, heat=500.0) == 0 and run(25.1, heat=500.0) == pytest.approx(500 / full)
    was_open = dict(AutoOpenPrev=0.05, AutoOutTPrev=24.0)       # (not measured: the outdoor air was as the zone)
    assert run(25.0, was_open, 500.0) == run(24.0, was_open, 500.0) == pytest.approx(500 / full)
    # ... until they need less than 0.1 % (40.2 W here); and to open, they need 0.3 %
    assert run(24.9, was_open, 40.3) == pytest.approx(40.3 / full) and run(24.9, was_open, 40.1) == 0
    assert run(25.1, heat=120.7) == pytest.approx(120.7 / full) and run(25.1, heat=120.5) == 0
    assert run(25.1, heat=0.0) == run(25.1, heat=-500.0) == 0
    # In the other HVAC modes nothing changes
    for mode in ('default', 'rule'):
        for hvac_mode in (0.0, 1.0):
            erl = _zone(mode)
            assert _timestep(erl, 26.0, 15.0, 26.0, 26.0, gains=500.0, mode=hvac_mode) == ((55.0, -55.0, 9.0), 9.0)


@pytest.mark.parametrize('existing_hvac', [False, True])
def test_the_conditions_of_default(existing_hvac):
    def opened(operative=26.0, outdoor=15.0, state=None, heat=1000.0, **others):
        given, opening = _timestep(_zone('default', existing_hvac, **(state or {})), operative, outdoor, 26.0, 24.0,
                                   gains=heat, **others)
        # Closed, the thermostat gets the setpoints of the zone (none without occupants: it keeps those it had)
        nobody = others.get('occupants') == 0 and others.get('design_day', 0) == 0
        assert given == (OPENED['default'] if opening > 0 else (55.0, -55.0, 0.0) if nobody else CLOSED)
        return opening > 0

    assert opened()
    # The HVAC system was on, the zone is at its cooling setpoint, the outdoor air is not cooler than it or is not above
    # the minimum outdoor temperature, the wind, nobody, a design day, and no opening needed
    assert not opened(cooling=500.0) and not opened(heating=500.0)
    assert opened(27.9) and not opened(28.0)
    assert opened(26.0, 25.9) and not opened(26.0, 26.0)
    assert opened(outdoor=10.1) and not opened(outdoor=10.0)
    assert opened(wind=10.0) and not opened(wind=10.1)
    assert not opened(occupants=0) and not opened(design_day=1.0) and not opened(occupants=0, design_day=1.0)
    assert not opened(heat=0.0) and not opened(25.0)
    # At VST and below it they stay open, while the zone needs them: 'default' closed them there
    was_open = dict(AutoOpenPrev=0.05, AutoOutTPrev=24.0)
    assert opened(25.0, state=was_open) and opened(24.5, state=was_open) and not opened(24.5, state=was_open, heat=0.0)


@pytest.mark.parametrize('existing_hvac', [False, True])
def test_the_thermostat_of_default_with_the_windows_open(existing_hvac):
    def setpoints(operative):
        # What ApplyAST_<zone> leaves, which the program of the automatic opening does not change with the windows open
        left = run_timestep(erl_of(zone_programs(existing_hvac)), operative, 15.0, control=4.0, programs=('Zone',))[:2]
        erl = _zone('default', existing_hvac, AutoOpenPrev=0.05, AutoOutTPrev=24.0)
        given, opening = _timestep(erl, operative, 15.0, 26.0, 24.0, gains=1000.0)
        assert opening > 0 and given == OPENED['default']
        return left

    # Above the ventilation setpoint, the setpoints of the last timestep with the windows closed; at it or below it,
    # where the automatic opening keeps them open, those of the timestep
    assert setpoints(25.1) == (55.0, -55.0)
    assert setpoints(25.0) == setpoints(24.5) == (ACST, AHST)


@pytest.mark.parametrize('existing_hvac', [False, True])
def test_the_conditions_of_the_rule(existing_hvac):
    def reason(operative=26.0, outdoor=15.0, radiant=26.0, air=None, state=None, heat=1000.0, **others):
        erl = _zone('rule', existing_hvac, **(state or {}))
        given, opening = _timestep(erl, operative, outdoor, radiant, 50 - radiant if air is None else air, gains=heat,
                                   **others)
        found = erl.get('WinReason_Z')
        nobody = others.get('occupants') == 0 and others.get('design_day', 0) == 0
        assert (opening > 0) == (found == 1)
        assert given == (OPENED['rule'] if opening > 0 else (100.0, -100.0, 0.0) if nobody else CLOSED)
        assert erl.get('AutoOpenPrev_Z') == opening and erl.get('AutoOutTPrev_Z') == outdoor
        reason.if_open = erl.get('OpTIfOpen_Z')
        return found

    was_open = dict(AutoOpenPrev=0.05, AutoOutTPrev=24.0)
    # The zone would be at VST with an opening that is not the whole
    assert reason() == 1 and reason.if_open == pytest.approx(VST)
    # [0] Nobody, or a design day
    assert reason(occupants=0) == 0 and reason(design_day=1.0) == 0 and reason(occupants=0, design_day=1.0) == 0
    # [2] The outdoor air takes no heat from the zone: its air is at 26 °C and gets 450 W, so that at 27 °C, 4.5 x 100 W
    # less for each kelvin, it would get none
    closed = dict(air=26.0, heat=450.0)
    assert reason(outdoor=27.0, **closed) == 2 and reason(outdoor=26.9, **closed) == 1
    # ... which is not whether it is cooler than the air of the zone: with the windows open they are nearly the same
    assert reason(25.6, 21.0, 27.0, air=21.0, state=dict(AutoOpenPrev=1.0, AutoOutTPrev=20.0), heat=2700.0,
                  out=-2000.0) == 1
    # [3] No opening needed
    assert reason(heat=0.0) == 3 and reason(25.0) == 3
    # [4] Too cold with the windows open; closed, a zone so cold does not open them (3)
    assert reason(21.0, state=was_open) == 4 and reason(21.1, state=was_open) == 1
    assert reason(21.0) == 3
    # [5] It would be at its cooling setpoint with that opening: the surfaces at 31 °C, 20 °C outdoors and an air that,
    # at 19 °C, would get 8,950 W and gets 450 W less for each kelvin. With the windows open in full, whose flow is
    # expected to take away 1,340 W for each kelvin (not the 4,020 that their opening counts on), it is at
    # 20 + 8500/(450 + 1340) = 24.75 °C, and the zone at 27.87 °C
    hot = dict(outdoor=20.0, radiant=31.0)
    assert reason(heat=8950.0, **hot) == 1 and reason.if_open == pytest.approx((31 + 20 + 8500 / 1790) / 2)
    assert reason(heat=9450.0, **hot) == 5 and reason.if_open == pytest.approx((31 + 20 + 9000 / 1790) / 2)
    # ... 0.1 K below it to open them: at 27.96 °C they stay open, and do not open
    assert reason(heat=9250.0, **hot) == 5 and reason.if_open == pytest.approx((31 + 20 + 8800 / 1790) / 2)
    assert reason(heat=9250.0, state=dict(AutoOpenPrev=0.05, AutoOutTPrev=19.0), **hot) == 1
    # ... although the coil was cooling it, which 'default' does not allow; and whatever it is at, also with the windows
    # open
    assert reason(cooling=500.0) == 1 and reason(28.5, cooling=500.0) == 1
    assert reason(28.5, state=was_open) == 1
    # In a calm, with 268 W for each kelvin and an opening that counts on 402, a tenth of the largest flow: with 3,000
    # W to remove, the windows open 3000/3618 of the whole and take away 2,000 W, and not the 2,412 that they would in
    # full
    calm = dict(AutoOpenPrev=0.5, AutoOutTPrev=24.0, AutoMost=FIRST, AutoFlow=268.0, AutoUsual=268.0)
    assert reason(heat=3000.0, state=calm) == 1 and reason.if_open == pytest.approx(
        VST + 1000 / (2 * (450 + 268 * 3000 / 3618)))
    # ... and with more than they can take away open in full, what they take away so
    assert reason(heat=4500.0, state=calm) == 1 and reason.if_open == pytest.approx(VST + (4500 - 2412) / (2 * 718))
    # [6] Heated, the minimum outdoor temperature and the wind
    assert reason(heating=500.0) == 6
    assert reason(outdoor=10.0) == 6 and reason(outdoor=10.1) == 1
    assert reason(wind=10.1) == 6 and reason(wind=10.0) == 1


def test_the_timesteps_before_the_first_environment():
    # EnergyPlus runs two timesteps of the first day before BeginNewEnvironment, which is when InitAutoOpening runs, and
    # EnergyPlus 26.1 stops there if a program does operations with variables that nothing has set (its comparisons take
    # them as 0): the program of the opening sets the state itself, as the rule (see test_window_rule.py)
    for mode in ('default', 'rule'):
        erl, expected = _zone(mode), _zone(mode)
        for name in ao.STATE:
            erl.set(f'{name}_Z', 0.0)
        arguments = dict(operative=26.0, outdoor=14.0, radiant=26.0, air=24.0, gains=1000.0)
        found = _timestep(erl, **arguments)
        assert found == _timestep(expected, **arguments) == (OPENED[mode], pytest.approx(1000 / (FIRST * 10)))
        assert {name: erl.get(f'{name}_Z') for name in ao.STATE} == {
            name: expected.get(f'{name}_Z') for name in ao.STATE}
        # ... and does not touch it from then on
        _timestep(erl, 25.5, 14.0, 26.0, 24.0, gains=1000.0, out=-900.0)
        assert erl.get('AutoFlow_Z') == pytest.approx(90 / found[1]) == pytest.approx(erl.get('AutoUsual_Z'))
    assert ao.opening_program_lines('Z')[1:5] == ['if AutoPerK_Z > 0', 'else', 'run InitAutoOpening', 'endif']


def test_all_the_windows_of_the_zone_open_the_same():
    for mode in ('default', 'rule'):
        erl = _zone(mode, windows=('A', 'B', 'C'))          # (_timestep checks it)
        assert _timestep(erl, 26.0, 14.0, 26.0, 24.0, gains=500.0)[1] == pytest.approx(500 / (FIRST * 10))


# The models ---------------------------------------------------------------------------------------------------------

def _assert_zone(idf, zone, mode, stock, existing_hvac=False):
    """That a zone has the programs, the sensors and the outputs of the automatic opening with a mode, and nothing of
    what it does not need; or none of them (``mode`` None)."""
    programs, windows = programs_of(idf), _windows(programs_of(idf), zone)
    run, own = programs[f'RunACCIS_{zone}'], stock[f'RunACCIS_{zone}']
    added = {None: [], 'default': [f'run SetAutoOpening_{zone}', f'run ApplyAutoOpening_{zone}'],
             'rule': [f'run SetAutoOpening_{zone}', f'run ApplyWindowRule_{zone}']}[mode]
    # In that order, right after the programs of the windows
    assert [line for line in run if line not in own] == added
    if mode:
        after = run.index(f'run SetWindowOperation_{windows[-1]}') + 1
        assert run[after:after + 2] == added
        assert programs[f'SetAutoOpening_{zone}'] == ao.opening_program_lines(zone, existing_hvac)
        lines = {'default': ao.default_program_lines, 'rule': wr.automatic_rule_program_lines}[mode]
        assert programs[added[1][len('run '):]] == lines(zone, windows, existing_hvac)
    for prefix, modes in ((ao.OPENING_PREFIX, ('default', 'rule')), (ao.APPLY_PREFIX, ('default',)),
                          (wr.PROGRAM_PREFIX, ('rule',))):
        assert (f'{prefix}{zone}' in programs) == (mode in modes)
    # The sensors read the zone, as that of its operative temperature
    sensors = {str(sensor.Name): (str(sensor.OutputVariable_or_OutputMeter_Index_Key_Name),
                                  str(sensor.OutputVariable_or_OutputMeter_Name))
               for sensor in idf.idfobjects['EnergyManagementSystem:Sensor']}
    key = sensors[f'{zone}_OpT'][0]
    assert {name: value for name, value in sensors.items() if name in {
        f'{zone}_{suffix}' for suffix in (*ao.SENSORS, 'AirT')}} == ({} if mode is None else {
            f'{zone}_{suffix}': (key, output) for suffix, output in ao.SENSORS.items()})
    outputs = _names(idf, 'EnergyManagementSystem:OutputVariable')
    expected = {None: (), 'default': ao.OUTPUTS,
                'rule': (*ao.OUTPUTS, 'Window Decision', *wr.AUTOMATIC_OUTPUTS)}[mode]
    assert {name for name in outputs
            for output in (*ao.OUTPUTS, *wr.AUTOMATIC_OUTPUTS, *mmc.OUTPUTS['rule'])
            if name == f'{output}_{zone}'} == {f'{output}_{zone}' for output in expected}
    declared = [str(value) for variable in idf.idfobjects['EnergyManagementSystem:GlobalVariable']
                for value in variable.fieldvalues[1:]]
    assert len(declared) == len(set(declared))
    state = {f'{name}_{zone}' for name in (*ao.STATE, *(variable for variable, _ in ao.OUTPUTS.values()))}
    assert state & set(declared) == (state if mode else set())
    # The rule does not measure on its own there
    assert not {f'{name}_{zone}' for name in (*wr.STATE, 'AirTRead')} & set(declared)
    assert all((f'{name}_{zone}' in declared) == (mode == 'rule') for name in ('WinReason', 'OpTIfOpen'))


@needs_idd
def test_modify_accis_gives_the_automatic_opening_to_each_zone(tmp_path):
    from accim.sim.accis import load_idf, modify_accis

    idf = _model(tmp_path, script_type='vrf_mm')
    modify_accis(idf, hvac_mode=2, ventilation_control=0)
    stock, objects = programs_of(idf), _values(idf)
    assert not ao.has_automatic_opening(idf) and not mmc.has_control_code(idf)

    # A mode for each zone
    modify_accis(idf, ventilation_control=4, zone_arguments={ZONES[1]: RULE})
    _assert_zone(idf, ZONES[0], 'default', stock)
    _assert_zone(idf, ZONES[1], 'rule', stock)
    programs = programs_of(idf)
    assert programs[ao.INIT_PROGRAM] == ao.init_program_lines(ao.zones_with_automatic_opening(idf))
    assert wr.INIT_PROGRAM not in programs
    assert programs['SetVST'] == pl.with_automatic_opening(stock['SetVST'], True) != stock['SetVST']
    managers = {str(manager.Name): str(manager.EnergyPlus_Model_Calling_Point)
                for manager in idf.idfobjects['EnergyManagementSystem:ProgramCallingManager']}
    assert managers[ao.INIT_PROGRAM] == 'BeginNewEnvironment' and wr.INIT_PROGRAM not in managers
    # Written again nothing changes, and the model is read with them
    given = _values(idf)
    mmc.set_mixed_mode_control_code(idf)
    assert _values(idf) == given
    _save(idf, tmp_path / 'automatic.idf')
    again = load_idf(tmp_path / 'automatic.idf')
    assert sorted(ao.zones_with_automatic_opening(again)) == ZONES and ao.has_automatic_opening(again)

    # A zone with it and the other with the rule and another ventilation control: that one measures on its own
    modify_accis(idf, zone_arguments={ZONES[1]: dict(ventilation_control=2)})
    programs = programs_of(idf)
    _assert_zone(idf, ZONES[0], 'default', stock)
    assert programs[f'ApplyWindowRule_{ZONES[1]}'] == wr.rule_program_lines(ZONES[1], _windows(programs, ZONES[1]))
    assert programs[wr.INIT_PROGRAM] == wr.init_program_lines(ZONES[1:])
    assert programs[ao.INIT_PROGRAM] == ao.init_program_lines(ZONES[:1])
    assert f'SetAutoOpening_{ZONES[1]}' not in programs
    # ... and back in both
    modify_accis(idf, mixed_mode_control='rule', ventilation_control=4)
    for zone in ZONES:
        _assert_zone(idf, zone, 'rule', stock)
    assert wr.INIT_PROGRAM not in programs_of(idf)
    # The other calls keep it; and without it, the programs and the objects of before
    modify_accis(idf, max_wind_speed=50)
    for zone in ZONES:
        _assert_zone(idf, zone, 'rule', stock)
    modify_accis(idf, mixed_mode_control='default', ventilation_control=0, max_wind_speed=1000)
    assert not ao.has_automatic_opening(idf)
    for zone in ZONES:
        _assert_zone(idf, zone, None, stock)
    left = programs_of(idf)
    assert left.keys() == stock.keys()
    assert all(left[name] == lines for name, lines in stock.items() if not name.startswith('SetInputData_'))
    left = _values(idf)
    assert {key for key in left if left[key] != objects.get(key)} <= {'ENERGYMANAGEMENTSYSTEM:PROGRAM',
                                                                      'ENERGYMANAGEMENTSYSTEM:GLOBALVARIABLE'}


@needs_idd
def test_with_the_option_of_the_hvac_system(tmp_path):
    from accim.sim.accis import modify_accis

    # With 'default', the thermostat loses its setpoints with the option while the windows are open: its program runs
    # after the one that decides it, whichever comes first
    for name, calls in (('together', [dict(AUTOMATIC, hvac_off_with_windows_open=True)]),
                        ('before', [dict(hvac_off_with_windows_open=True), AUTOMATIC]),
                        ('after', [AUTOMATIC, dict(hvac_off_with_windows_open=True)])):
        (tmp_path / name).mkdir()
        idf = _model(tmp_path / name, script_type='vrf_mm')
        for call in (dict(hvac_mode=2), *calls):
            modify_accis(idf, **call)
        for zone in ZONES:
            run = programs_of(idf)[f'RunACCIS_{zone}']
            assert run.index(f'run ApplyHVACoff_{zone}') == run.index(f'run ApplyAutoOpening_{zone}') + 1, name
        # Without the automatic opening, the option stays after the programs of the windows
        modify_accis(idf, ventilation_control=0)
        run = programs_of(idf)[f'RunACCIS_{ZONES[0]}']
        assert f'run ApplyAutoOpening_{ZONES[0]}' not in run
        assert run.index(f'run ApplyHVACoff_{ZONES[0]}') > run.index(
            f'run SetWindowOperation_{_windows(programs_of(idf), ZONES[0])[-1]}')


@needs_idd
def test_the_ventilation_setpoint_of_a_hook(tmp_path):
    from accim.sim import comfort_hooks
    from accim.sim.accis import modify_accis
    from accim.sim.ems.hook_setpoints import ventilation_program_lines

    # The zones whose setpoints a hook gives have the middle of them as their ventilation setpoint with 0 and 2: also
    # with 4, given before or after the hook
    assert ventilation_program_lines('Z', automatic=True) != ventilation_program_lines('Z')
    hook = dict(set_cooling_setpoint=27, set_heating_setpoint=21, met=1.1, clo=0.5, air_speed=0.1, method='bisection')
    for name in ('before', 'after'):
        (tmp_path / name).mkdir()
        idf = _model(tmp_path / name, script_type='vrf_mm')
        modify_accis(idf, hvac_mode=2, ventilation_control=0)
        if name == 'after':
            comfort_hooks.apply_set_setpoints(idf, **hook)
        modify_accis(idf, zone_arguments={ZONES[0]: AUTOMATIC})
        if name == 'before':
            comfort_hooks.apply_set_setpoints(idf, **hook)
        programs = programs_of(idf)
        for zone, automatic in zip(ZONES, (True, False)):
            assert programs[f'ApplyHookVST_{zone}'] == ventilation_program_lines(zone, automatic=automatic), name
        modify_accis(idf, ventilation_control=2)
        assert all(programs_of(idf)[f'ApplyHookVST_{zone}'] == ventilation_program_lines(zone) for zone in ZONES)


@needs_idd
def test_it_is_of_mixed_mode_and_of_the_zones_with_windows(tmp_path, monkeypatch):
    from accim.sim import accis
    from accim.sim.ems.programs import set_program_lines

    for name in ('ac', 'mm'):
        (tmp_path / name).mkdir()
    # In full air-conditioning the input means nothing, as that of the other ventilation controls
    idf = _model(tmp_path / 'ac', script_type='vrf_ac')
    before = programs_of(idf)
    accis.modify_accis(idf, ventilation_control=4)
    assert not ao.has_automatic_opening(idf) and programs_of(idf).keys() == before.keys()

    # A zone without windows that accim opens needs no program
    idf = _model(tmp_path / 'mm', script_type='vrf_mm')
    accis.modify_accis(idf, hvac_mode=2, ventilation_control=0)
    run = idf.getobject('EnergyManagementSystem:Program', f'RunACCIS_{ZONES[0]}')
    set_program_lines(run, [line for line in programs_of(idf)[f'RunACCIS_{ZONES[0]}']
                            if not line.startswith('run SetWindowOperation_')])
    stock = programs_of(idf)
    accis.modify_accis(idf, ventilation_control=4)
    _assert_zone(idf, ZONES[0], None, stock)
    _assert_zone(idf, ZONES[1], 'default', stock)
    accis.modify_accis(idf, ventilation_control=0)
    # Programs that are not those of accim, and a sensor with a name of these, are not written over. (accim 1.0.0 had no
    # sensor of the design days, which the programs read: until the review of 2026-12-28 its models got them, and
    # EnergyPlus stopped)
    values = _values(idf)
    for name, control in itertools.product((f'{ZONES[1]}_OutT', 'DesignDay'), ('default', 'rule')):
        sensor = idf.getobject('EnergyManagementSystem:Sensor', name)
        sensor.Name = 'Mine'
        with pytest.raises(ValueError, match=(
                rf"zone '({'|'.join(ZONES)})' are not those of mixed mode of this version .*ventilation_control 4")):
            accis.modify_accis(idf, ventilation_control=4, mixed_mode_control=control)
        sensor.Name = name
        assert _values(idf) == values, (name, control)
    idf.newidfobject('EnergyManagementSystem:Sensor', Name=f'{ZONES[1]}_HeatOut',
                     OutputVariable_or_OutputMeter_Index_Key_Name='BLOCK1:ZONE2',
                     OutputVariable_or_OutputMeter_Name='Zone Air Relative Humidity')
    values = _values(idf)
    for control in ('default', 'rule'):
        with pytest.raises(ValueError,
                           match=f'EMS sensor {ZONES[1]}_HeatOut that reads another output .*ventilation_control=4'):
            accis.modify_accis(idf, ventilation_control=4, mixed_mode_control=control)
        assert _values(idf) == values
    # The models with the ACCIS of earlier versions of accim do not have it
    monkeypatch.setattr(accis, 'input_programs', lambda idf: {})
    with pytest.raises(ValueError, match=r'earlier version of accim, which has no automatic opening'):
        accis.modify_accis(idf, ventilation_control=4)


@needs_idd
def test_addaccis_writes_it_in_its_output_idfs(tmp_path, monkeypatch):
    from accim.sim.accis import AddAccis, load_idf

    def run(name, **changed):
        folder = tmp_path / name
        folder.mkdir()
        shutil.copy(SAMPLE_IDF, folder / 'model.idf')
        monkeypatch.chdir(folder)
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            AddAccis(**{**ARGUMENTS, **changed})
        return {re.search(r'HM_(\d).*VC_(\w)', path.name).groups(): path for path in folder.glob('model[[]*.idf')}

    # HVAC mode 1 has ventilation controls 0 and 1 only, and HVAC mode 0 none
    found = run('modes', hvac_mode=[0, 1, 2], ventilation_control=[0, 2, 4])
    assert sorted(found) == [('0', 'X'), ('1', '0'), ('2', '0'), ('2', '2'), ('2', '4')]
    texts = {key: path.read_text(errors='replace') for key, path in found.items()}
    assert all(('AutoOpening' in text, pl.VST_AT_THE_CENTRE_AUTOMATIC in text) == (key == ('2', '4'),) * 2
               for key, text in texts.items())
    stock, idf = programs_of(load_idf(found['2', '0'])), load_idf(found['2', '4'])
    for zone in ZONES:
        _assert_zone(idf, zone, 'default', stock)
    # Its outputs are requested at timestep frequency only
    assert not any(output in str(requested.Variable_Name) for output in ao.OUTPUTS
                   for requested in idf.idfobjects['Output:Variable'])
    # The rule, and another ventilation control in a zone
    [path] = run('each', **RULE, ventilation_control=[4], output_frequencies=['timestep'],
                 zone_arguments={'Block1:Zone2': dict(ventilation_control=0, mixed_mode_control='default')}).values()
    idf = load_idf(path)
    _assert_zone(idf, ZONES[0], 'rule', stock)
    _assert_zone(idf, ZONES[1], None, stock)
    requested = [str(output.Variable_Name) for output in idf.idfobjects['Output:Variable']]
    assert all(requested.count(f'{output}_{ZONES[0]}') == 1
               for output in (*ao.OUTPUTS, *wr.AUTOMATIC_OUTPUTS, 'Window Decision'))

    # What is not valid is an error before anything is written
    folder = tmp_path / 'wrong'
    folder.mkdir()
    shutil.copy(SAMPLE_IDF, folder / 'model.idf')
    monkeypatch.chdir(folder)
    for given in (dict(ventilation_control=[5]),
                  dict(ventilation_control=[0], zone_arguments={'Block1:Zone1': dict(ventilation_control=5)})):
        with pytest.raises(ValueError, match='ventilation_control'):
            AddAccis(**{**ARGUMENTS, **given})
    assert [path.name for path in folder.iterdir()] == ['model.idf']


def _said(call, start='The automatic opening of the windows'):
    """The warnings of a call that begin with a text, and what the call gives."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        given = call()
    return [str(w.message) for w in caught if str(w.message).startswith(start)], given


@needs_idd
def test_the_warning_of_the_openings_out_of_proportion(tmp_path, monkeypatch):
    from accim.sim.accis import AddAccis, load_idf, modify_accis

    def with_heights(path, height):
        # The openings of the windows of the first zone, with names that are not those of DesignBuilder: accim opens
        # those in full with 'vrf_mm' (check_ventilation)
        idf = load_idf(SAMPLE_IDF)
        openings = {o.Name: o for o in idf.idfobjects['AirflowNetwork:MultiZone:Component:DetailedOpening']}
        for surface in idf.idfobjects['AirflowNetwork:MultiZone:Surface']:
            name = str(surface.Leakage_Component_Name)
            if name.upper().startswith('BLOCK1:ZONE1') and name.endswith('_Win'):
                surface.Leakage_Component_Name = openings[name].Name = f'{name}dow'
                openings[name].Height_Factor_for_Opening_Factor_1 = height
        _save(idf, path)

    folder = tmp_path / 'models'
    folder.mkdir()
    monkeypatch.chdir(folder)
    with_heights(folder / 'model.idf', 0.05)
    automatic = {**ARGUMENTS, 'ventilation_control': [4]}
    said, _ = _said(lambda: AddAccis(**automatic))
    names = re.findall("'([^']*)'", said[0])
    assert len(said) == 1 and 0 < len(names) <= 3 and all(name.endswith('_Window') for name in names), said
    # Not if no zone with them has it, and nothing with an area in proportion
    for given in (dict(ventilation_control=[0]), dict(hvac_mode=[0]),
                  dict(zone_arguments={'Block1:Zone1': dict(ventilation_control=0)})):
        assert _said(lambda: AddAccis(**{**automatic, **given}))[0] == [], given
    assert len(_said(lambda: AddAccis(**{**automatic, 'ventilation_control': [0], 'zone_arguments': {
        'Block1:Zone1': dict(ventilation_control=4)}}))[0]) == 1

    # modify_accis: of the zones that get it in the call, also by default, and not of those that keep it
    idf = _model(tmp_path, script_type='vrf_mm')
    for component in idf.idfobjects['AirflowNetwork:MultiZone:Component:DetailedOpening']:
        component.Height_Factor_for_Opening_Factor_1 = 0.05
    for given, times in ((dict(hvac_mode=2), 1), (dict(ventilation_control=0), 0), (dict(ventilation_control=4), 1),
                         (dict(category=2), 0), (dict(hvac_mode=0), 0), (dict(hvac_mode=2), 1)):
        said, _ = _said(lambda: modify_accis(idf, **given))
        assert len(said) == times, (given, said)


@needs_idd
@pytest.mark.parametrize('mode', ['default', 'rule'])
def test_another_ventilation_control_written_by_hand(tmp_path, mode):
    # What the guide says (section 4.2.8.2, the limits): the programs of the automatic opening do not read VentCtrl, so
    # another value written in SetInputData_<zone> changes nothing until the next call of modify_accis, which writes the
    # programs of that value whatever its arguments are
    from accim.sim.accis import modify_accis
    from accim.sim.ems.inputs import input_programs, set_inputs

    idf = _model(tmp_path, script_type='vrf_mm')
    modify_accis(idf, hvac_mode=2, ventilation_control=4, mixed_mode_control=mode)
    programs = programs_of(idf)
    prefixes = ao.OPENING_PREFIX, wr.PROGRAM_PREFIX if mode == 'rule' else ao.APPLY_PREFIX
    for zone in ZONES:
        lines = [line for prefix in prefixes for line in programs[f'{prefix}{zone}']]
        assert 'if HVACmode == 2' in lines and not [line for line in lines if re.search('VentCtrl|MixedModeCtrl', line)]
    for program in input_programs(idf).values():
        assert set_inputs(program, {'VentCtrl': 0}) == []         # (the inputs that it does not have)
    assert ({name for name, lines in programs_of(idf).items() if lines != programs[name]}
            == {f'SetInputData_{zone}' for zone in ZONES})
    modify_accis(idf, category=2)
    assert not ao.has_automatic_opening(idf)
    given = _values(idf)
    modify_accis(idf, ventilation_control=0)
    assert _values(idf) == given


@needs_idd
def test_the_accis_that_a_model_already_has(tmp_path):
    from accim.sim.accis import modify_accis
    from accim.sim.ems.previous_accis import remove_options

    idf = _model(tmp_path, script_type='vrf_mm')
    modify_accis(idf, hvac_mode=2, ventilation_control=0)
    stock = programs_of(idf)
    modify_accis(idf, **AUTOMATIC, **RULE)
    # AddAccis again on that model: the output IDFs are those of the model without it
    removed = remove_options(idf)
    assert 'ventilation_control=4' in ' '.join(removed) and not ao.has_automatic_opening(idf)
    assert programs_of(idf).keys() == stock.keys()
    assert all(programs_of(idf)[name] == lines for name, lines in stock.items() if not name.startswith('SetInputData_'))


# The check of verify_accim_simulation, against the programs -----------------------------------------------------------

@pytest.mark.parametrize('mode', ['default', 'rule'])
def test_the_check_expects_what_the_programs_decide(mode):
    # The programs run by the Erl interpreter for 6000 timesteps of a zone whose air follows its heat balance, with
    # surfaces, gains, an outdoor air, windows and an infiltration that drift, against what the check calculates from
    # what the programs read and report, timestep by timestep
    from accim.utils.verification import _automatic_opening, _automatic_ventilates, _window_opening

    steps = 6000
    rng = np.random.default_rng(20261228)

    def drift(low, high, step):
        return (low + high) / 2 + (high - low) / 2 * np.sin(np.cumsum(rng.uniform(-step, step, steps)))

    drifts = dict(radiant=drift(20.0, 31.0, 0.3), gains=drift(-300.0, 2500.0, 0.5), changes=drift(10.0, 200.0, 0.3),
                  outdoor=drift(6.0, 30.0, 0.3), leak=drift(0.0, 2.0, 0.3))
    wind, occupants = rng.uniform(0, 10.4, steps), (rng.random(steps) < 0.95).astype(float)
    design_day = (rng.random(steps) < 0.01).astype(float)
    room = _Room(_zone(mode), radiant=drifts['radiant'][0])
    names = ('AutoOpening', 'AutoHeat', 'AutoFull', 'OpTIfOpen', 'WinReason')
    found = {name: np.empty(steps) for name in (*names, 'window')}
    operative, cooling, heating = (np.empty(steps) for _ in range(3))
    for step in range(steps):
        for name, values in drifts.items():
            setattr(room, name, values[step])
        # (in some timesteps, an operative temperature below the heating setpoint)
        room.operative -= 6 * (rng.random() < 0.03)
        operative[step] = room.operative
        cooling[step] = 900.0 if operative[step] > 27 and rng.random() < 0.5 else 0.0
        heating[step] = 300.0 if not cooling[step] and rng.random() < 0.05 else 0.0
        found['window'][step] = room.step(cooling=cooling[step], heating=heating[step], occupants=occupants[step],
                                          wind=wind[step], design_day=design_day[step])
        for name in names if mode == 'rule' else names[:3]:
            found[name][step] = room.erl.get(f'{name}_Z')

    def constant(value):
        return np.full(steps, value)

    values = dict(operative=operative.copy(), outdoor=drifts['outdoor'], radiant=drifts['radiant'], wind=wind,
                  occupants=occupants, design_day=design_day, hvac_off=(cooling == 0) & (heating == 0),
                  cooling_setpoint=constant(ACST), heating_setpoint=constant(AHST),
                  cooling_setpoint_no_tolerance=constant(ACST + 0.1), ventilation_setpoint=constant(VST),
                  minimum_outdoor=constant(10.0), MaxWindSpeed=10.0, MultiplierVOF=0.25, MinTempDiffVOF=1.0,
                  MaxTempDiffVOF=6.0, heat=found['AutoHeat'], full=found['AutoFull'], if_open=found['OpTIfOpen'])
    values['operative'][0] = np.nan                 # the first timestep of an environment, which is not checked
    was_open = np.r_[False, found['window'][:-1] > 0]
    values['automatic'] = _automatic_opening(values, was_open)
    assert np.isnan(values['automatic'][0])
    np.testing.assert_allclose(values['automatic'][1:], found['AutoOpening'][1:], rtol=1e-9, atol=1e-12)
    state = None
    if mode == 'rule':
        ventilates, known, reasons = _automatic_ventilates(values, wind <= 10.0, was_open, heating)
        np.testing.assert_array_equal(reasons[1:], found['WinReason'][1:])
        assert set(reasons[1:]) == {0, 1, 2, 3, 4, 5, 6} and not known[0] and known[1:].all()
        state = ventilates, known
    window = _window_opening(2, 4, values, state)
    np.testing.assert_allclose(window[1:], found['window'][1:], rtol=1e-9, atol=1e-12)
    # All of what it does: open in full, a part and the least, and closed
    opened = found['window'][found['window'] > 0]
    assert ((opened == 1).sum() > 50 and (opened < 1).sum() > 300 and (opened < 0.02).sum() > 50
            and len(opened) < steps - 500), (len(opened), (opened == 1).sum(), (opened < 0.02).sum())
    # In the other HVAC modes: closed in full air-conditioning, and not a ventilation control of natural ventilation
    assert not np.nansum(_window_opening(0, 4, values)) and _window_opening(1, 4, values) is None


# EnergyPlus -----------------------------------------------------------------------------------------------------------

def _of_the_zones(frame):
    """The opening factor of the windows of each zone, which is the same in all of them, its operative temperature and
    its ventilation setpoint, from the outputs at timestep frequency of the csv file of EnergyPlus."""
    frame.columns = [column.strip() for column in frame.columns]
    found = {}
    for zone in ZONES:
        key = zone.replace('_', ':', 1).upper()
        columns = {name: [column for column in frame if column.upper().startswith(start.upper()) and text in column
                          and column.endswith('(TimeStep)')]
                   for name, (start, text) in dict(
                       opening=(f'{key}_WALL', 'Opening Factor'), operative=(f'{key}:', 'Zone Operative Temperature'),
                       middle=('EMS:', f'Ventilation Setpoint Temperature_{zone} ')).items()}
        assert len(columns['opening']) == 3 and len(columns['operative']) == len(columns['middle']) == 1, columns
        assert (frame[columns['opening']].nunique(axis=1) == 1).all(), zone
        found[zone] = {name: frame[names[0]] for name, names in columns.items()}
    return found


def _assert_held(zone, opening, operative, middle):
    """That the windows of a zone, while they are open a part of what they can, hold it at its ventilation setpoint,
    and that it is not much below it in any timestep, that in which they open included."""
    away, was_open = operative - middle, opening.shift(1, fill_value=0) > 0
    part = away[(opening > 0) & (opening < 1) & was_open]
    assert len(part) > 40 and part.abs().mean() < 0.25 and part.abs().max() < 1, (zone, part.describe())
    first = away[(opening > 0) & ~was_open]
    assert len(first) and first.min() > -0.5 and away[opening > 0].min() > -1, (zone, first.describe())


@needs_energyplus
def test_the_automatic_opening_in_energyplus(tmp_path, capsys):
    # The sample model in Seville, 8 to 10 April (EnergyPlus 25.1), EN 16798-1 category II, HVAC mode 2, 'default' in a
    # zone and 'rule' in the other: the windows hold the zones at their ventilation setpoint, and
    # verify_accim_simulation, which calculates the opening of every timestep, finds no mismatch
    from accim.utils.verification import verify_accim_simulation

    from .test_verification import _add_accis, _energyplus, _run_energyplus, _window_surfaces

    building = _add_accis(tmp_path, 'timestep', {'Block1:Zone2': RULE}, script_type='vrf_mm', output_type='detailed',
                          comfort_standard=[1], category=[2], comfort_mode=[3], hvac_mode=[2], ventilation_control=[4])
    # What the programs read, for the end of the test
    for name in ao.SENSORS.values():
        building.newidfobject('Output:Variable', Key_Value='*', Variable_Name=name, Reporting_Frequency='Timestep')
    surfaces = _window_surfaces(building)
    eso, model = _run_energyplus(tmp_path, building, (4, 8), (4, 10))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        result = verify_accim_simulation(str(eso), str(model), eplus_install_dir=str(_energyplus()))
    output = capsys.readouterr().out
    assert '** Severe' not in (tmp_path / 'out' / 'run.err').read_text(errors='replace')
    assert result.empty and len(surfaces) == 6, output
    for zone in ZONES:
        [line] = [line for line in output.splitlines() if line.startswith(f"  '{zone}' Check2_AutomaticOpening")]
        assert re.search(r': 0 mismatch\(es\) in 431 timesteps$', line), line
    for window in surfaces:
        [line] = [line for line in output.splitlines() if line.startswith(f"  '{window}' Check2_OpeningFactor")]
        checked, opened = map(int, re.search(r': 0 mismatch\(es\) in (\d+) timesteps; open in (\d+)$', line).groups())
        assert checked == 431 and opened > 50, line

    frame = pd.read_csv(eso.with_suffix('.csv'))
    for zone, values in _of_the_zones(frame).items():
        _assert_held(zone, **values)
        # The heats that the EMS reports against the balance of the air of the zone that EnergyPlus reports: the means
        # of each timestep, where the EMS reads the last value of the previous one (they are nearly the same when the
        # air does not change)
        key = zone.replace('_', ':', 1).upper()
        read = {suffix: frame[f'{key}:{name} [{"C" if "Temperature" in name else "W"}](TimeStep)']
                for suffix, name in ao.SENSORS.items()}

        def reported(name):
            [column] = [column for column in frame if column.startswith(f'EMS:{name}_{zone} ')
                        and column.endswith('(TimeStep)')]
            return frame[column]

        wanted, opening = 2 * values['middle'] - read['RadT'], values['opening']
        volume = reported('Zone Air Volume')
        outdoor = frame[f'{key}:Zone Outdoor Air Drybulb Temperature [C](TimeStep)']
        # What the outdoor air takes away for each kelvin: the infiltration, with the windows closed
        taken = (read['HeatOut'] / (outdoor - read['AirEnd'])).where(read['AirEnd'] - outdoor > 0.6)
        leak = taken.where(opening == 0).ffill()
        heat = (4.5 * volume * (read['AirEnd'].shift(1) - wanted) - leak.shift(1) * (wanted - outdoor)
                + (read['HeatGains'] + read['HeatSurf'] + read['HeatZones']).shift(1))
        # (and what the HVAC system gives to the air when its coils are off: that of its fan)
        coils = reported('Cooling Coil Rate Read by the EMS') + reported('Heating Coil Rate Read by the EMS')
        system = (read['HeatSysAir'] + read['HeatSysConv']).shift(1)
        assert (coils == 0).sum() > 100 and system[coils == 0].median() > 50
        heat += system.where(coils == 0, 0)
        steady = read['AirEnd'].diff().abs().shift(1) < 0.1
        assert steady.sum() > 100
        error = (reported('Automatic Opening Heat to Remove') - heat)[steady].abs()
        assert error.median() < 0.005 * heat.abs().median()
        flow = ((taken - leak) / opening).shift(1)
        most = steady & (opening.shift(1) > 0) & (taken > 2 * leak).shift(1, fill_value=False)
        assert most.sum() > 10
        assert (reported('Automatic Opening Heat Fully Open') / (flow * (wanted - outdoor)) - 1)[
            most].abs().median() < 0.005


@needs_energyplus
def test_the_automatic_opening_with_the_existing_hvac_systems_in_energyplus(tmp_path):
    # The sample model with PTACs ('ex_mm'), 'default' in a zone and 'rule' in the other, 8 to 10 April in Seville with
    # the zones always occupied: the windows hold them at their ventilation setpoint, and with the rule no PTAC cools
    # nor heats with them open
    from accim.sim.accis import add_accis_to_idf, modify_accis
    from accim.sim.apmv import set_zones_always_occupied

    from ._optional import read_model
    from .test_hvac_off import _run

    source = tmp_path / 'exptac.idf'
    source.write_bytes(lzma.decompress(
        (REPO / 'tests' / 'core' / 'golden_master' / 'inputs' / 'exptac.idf.xz').read_bytes()))
    model = read_model(source)
    set_zones_always_occupied(model, verbose=False)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(model, script_type='ex_mm', output_type='standard', output_frequencies=['timestep'],
                         keep_existing_outputs=False, setpoint_type='temperature', verbose=False)
    run_period = model.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 4, 8
    run_period.End_Month, run_period.End_Day_of_Month = 4, 10
    modify_accis(model, comfort_standard=1, category=2, comfort_mode=3, hvac_mode=2, ventilation_control=0,
                 min_outdoor_temp_offset=50, max_wind_speed=50)
    stock = programs_of(model)
    for name in ('Cooling Coil Total Cooling Rate', 'Heating Coil Heating Rate', 'Zone Operative Temperature',
                 'AFN Surface Venting Window or Door Opening Factor'):
        model.newidfobject('Output:Variable', Key_Value='*', Variable_Name=name, Reporting_Frequency='Timestep')
    modify_accis(model, ventilation_control=4, zone_arguments={ZONES[1]: RULE})
    for zone, mode in zip(ZONES, ('default', 'rule')):
        _assert_zone(model, zone, mode, stock, existing_hvac=True)
    _save(model, tmp_path / 'automatic.idf')
    _run(tmp_path, ['automatic'], processes=1)
    frame = pd.read_csv(tmp_path / 'automatic' / 'run.csv')
    values = _of_the_zones(frame)
    for zone in ZONES:
        _assert_held(zone, **values[zone])
    rates = [column for column in frame if column.startswith('BLOCK1:ZONE2 ') and 'Coil' in column
             and 'Rate' in column and column.endswith('(TimeStep)')]
    assert len(rates) == 2 and not (frame.loc[values[ZONES[1]]['opening'] > 0, rates] > 0).any(axis=None)


def test_the_kinds_of_programs_do_not_share_names():
    # The prefixes of the programs of the zones of every mode: remove_ems_objects removes them by their whole names
    prefixes = [ao.OPENING_PREFIX, ao.APPLY_PREFIX, wr.PROGRAM_PREFIX, off.PROGRAM_PREFIX]
    assert not any(one != other and one.startswith(other) for one, other in itertools.permutations(prefixes, 2))
    assert not {*ao.STATE, 'AutoOpening'} & {*wr.STATE, 'WinReason'}
