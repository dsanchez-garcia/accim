"""Tests for the setpoints of the adaptive thermal heat balance (ATHB) in the backend of the Python API of EnergyPlus
(proposal A4 of accim 1.2.0, :mod:`accim.sim.comfort_hooks`).

The ATHB of pythermalcomfort (``pythermalcomfort.models.pmv_athb``, 4.8.1; Schweiker, 2022): met_adapted =
met − 0.234·trm/58.2, clo_adapted = 10^(−0.17168 − 0.000485·trm + 0.08176·met_adapted − 0.00527·trm·met_adapted), and
the ATHB_PMV of the thermal load of the PMV with them. The hook finds by bisection the operative temperatures whose
ATHB_PMV is the heating and cooling setpoints and gives them to the setpoint schedules of the ACCIS. The unit tests use
a fake controller; the last tests simulate an output IDF of AddAccis with EnergyPlus 25.1, through its Python API.
"""
import os
import pickle
import re
import shutil
import subprocess
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from accim.energyplus import default_energyplus_folder, find_energyplus
from accim.sim import comfort_hooks as ch

from ._optional import pythermalcomfort_models

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
EPW = REPO / 'Seville_Present.epw'
IDD_25_1 = default_energyplus_folder('25.1') / 'Energy+.idd'
needs_idd = pytest.mark.skipif(not (IDD_25_1.exists() and SAMPLE_IDF.exists()),
                               reason='needs EnergyPlus 25.1 and the sample IDF of the repository')
ZONES = ['Block1_Zone1', 'Block1_Zone2']
CALLING_POINT = 'BEGINTIMESTEPBEFOREPREDICTOR'


def test_the_adapted_metabolic_rate_and_clothing():
    # The formulas of pythermalcomfort.models.pmv_athb (4.8.1), with trm = 18 °C and met = 1.1 (v03, A4, test 2)
    met_adapted = 1.1 - 0.234 * 18 / 58.2
    assert ch.athb_met(1.1, 18) == pytest.approx(met_adapted, abs=1e-15)
    assert ch.athb_clo(1.1, 18) == pytest.approx(
        10 ** (-0.17168 - 0.000485 * 18 + 0.08176 * met_adapted - 0.00527 * 18 * met_adapted), abs=1e-15)
    # Warmer running means: lower metabolic rate and less clothing
    assert ch.athb_met(1.1, 25) < ch.athb_met(1.1, 18) and ch.athb_clo(1.1, 25) < ch.athb_clo(1.1, 18)


def test_the_athb_of_pythermalcomfort():
    pmv_athb = pythermalcomfort_models().pmv_athb
    for trm, met in ((10, 1.0), (18, 1.1), (26, 1.2)):
        athb = pmv_athb(tdb=25, tr=26, vr=0.1, rh=50, met=met, t_running_mean=trm).athb_pmv
        # The clothing of the behavioural adaptation of pythermalcomfort is that of athb_clo
        assert float(athb) == float(pmv_athb(tdb=25, tr=26, vr=0.1, rh=50, met=met, t_running_mean=trm,
                                             clo=ch.athb_clo(met, trm)).athb_pmv)
        assert ch.athb_pmv(25, 26, 0.1, 50, met, trm) == float(athb)
        assert ch.athb_pmv(25, 26, 0.1, 50, met, trm, clo=0.5) == float(
            pmv_athb(tdb=25, tr=26, vr=0.1, rh=50, met=met, t_running_mean=trm, clo=0.5).athb_pmv)


def test_the_bisection_brackets_the_setpoints():
    pythermalcomfort_models()
    hook = ch.AthbSetpointHook(['Z'])
    for trm in (5, 12, 18, 24, 28):
        for humidity in (30, 50, 70):
            heating, cooling = hook.operative_temperatures(humidity, trm)
            assert 10 < heating < cooling < 30
            # The ATHB_PMV grows with the operative temperature, and the setpoint is the middle of an interval of
            # 0.1 K or less in which it crosses the setpoint of the ATHB
            for temperature, target in ((heating, -0.5), (cooling, 0.5)):
                below = ch.athb_pmv(temperature - 0.05, temperature - 0.05, 0.1, humidity, 1.1, trm)
                above = ch.athb_pmv(temperature + 0.05, temperature + 0.05, 0.1, humidity, 1.1, trm)
                assert below <= target <= above
    # The setpoints of the ATHB out of the range of the operative temperature give its limits
    wide = ch.AthbSetpointHook(['Z'], athb_cooling_setpoint=10, athb_heating_setpoint=-10)
    assert wide.operative_temperatures(50, 18) == (10.0, 30.0)
    narrow = ch.AthbSetpointHook(['Z'], temperature_range=(22.0, 24.0))
    assert narrow.operative_temperatures(50, 18) == (22.0, 24.0)


class _Controller:
    """A fake ErlController: get and set of the variables of a dictionary (in upper case, as Erl)."""

    def __init__(self, values, after_programs=()):
        self.values = {name.upper(): value for name, value in values.items()}
        self.after_programs = list(after_programs)

    def get(self, name, program=None):
        return self.values.get(name.upper())

    def set(self, name, value):
        self.values[name.upper()] = value


def _given(controller, zone):
    """The setpoints that a hook gave to the ACCIS of a zone (accim.sim.ems.hook_setpoints), or None."""
    if controller.get(f'HookSetpoints_{zone}') != 1:
        return None
    return controller.get(f'HookAHST_{zone}'), controller.get(f'HookACST_{zone}')


def _set_inputs(controller, zone):
    """The inputs of the SET of a zone that a hook of the SET set in a controller (the EMS global variables of
    accim.sim.comfort_hooks.SET_INPUT_OUTPUTS), in the order of the arguments of standard_effective_temperature: the
    air temperature, the mean radiant temperature, the air speed, the relative humidity, the metabolic rate, the
    clothing insulation and the posture (1 or 2); None for those that it did not set."""
    return [controller.get(f'{prefix}_{zone}') for prefix, _ in ch.SET_INPUT_OUTPUTS.values()]


def test_the_hook_sets_the_setpoints_and_the_outputs():
    pythermalcomfort_models()
    hook = ch.AthbSetpointHook(ZONES, athb_cooling_setpoint=0.7, athb_heating_setpoint=-0.7, met=1.2, air_speed=0.15)
    assert hook.runs_before_programs
    controller = _Controller({'RMOT': 21.0, 'ATHB_MAT_Block1_Zone1': 26.0, 'ATHB_MRT_Block1_Zone1': 27.0,
                              'ATHB_RH_Block1_Zone1': 55.0, 'ATHB_MAT_Block1_Zone2': 22.0,
                              'ATHB_MRT_Block1_Zone2': 21.5, 'ATHB_RH_Block1_Zone2': 40.0})
    # Only at the beginning of the timesteps, before the programs of the ACCIS
    hook(controller, 'BEGINNEWENVIRONMENT')
    assert _given(controller, 'Block1_Zone1') is None
    hook(controller, CALLING_POINT)
    for zone, (air, radiant, humidity) in {'Block1_Zone1': (26.0, 27.0, 55.0),
                                           'Block1_Zone2': (22.0, 21.5, 40.0)}.items():
        heating, cooling = hook.operative_temperatures(humidity, 21.0)
        # The setpoints go to the ACCIS (the program ApplyHookSetpoints_<zone>), not to the actuators
        assert _given(controller, zone) == (heating, cooling)
        assert controller.get(f'ACST_Act_{zone}') is None
        assert hook.setpoints[zone] == (heating, cooling)
        assert controller.get(f'ATHB_PMV_{zone}') == ch.athb_pmv(air, radiant, 0.15, humidity, 1.2, 21.0)
        assert controller.get(f'ATHB_clo_{zone}') == ch.athb_clo(1.2, 21.0)
        assert controller.get(f'ATHB_met_{zone}') == ch.athb_met(1.2, 21.0)
        # The relative humidity that the hook read, with which verify_accim_simulation calculates it again
        assert controller.get(f'HookRH_{zone}') == humidity
    # With a given clothing insulation, there is no behavioural adaptation
    fixed = ch.AthbSetpointHook(['Block1_Zone1'], clo=0.6)
    fixed(controller, CALLING_POINT)
    assert controller.get('ATHB_clo_Block1_Zone1') == 0.6
    # Without the values of the sensors, no setpoint and no output of the ATHB is set, and the relative humidity that
    # the hook read is 0 (the hook did not have it; before the output HookRH_<zone>, nothing was set). The flag of each
    # zone is -1: the hook has run, so the program WarnMissingHook does not write that it is missing
    not_given = {'HOOKRH_BLOCK1_ZONE1': 0.0, 'HOOKRH_BLOCK1_ZONE2': 0.0, 'HOOKSETPOINTS_BLOCK1_ZONE1': -1.0,
                 'HOOKSETPOINTS_BLOCK1_ZONE2': -1.0}
    empty = _Controller({'RMOT': 21.0})
    hook(empty, CALLING_POINT)
    assert empty.values == {'RMOT': 21.0, **not_given}
    # So without the running mean outdoor temperature
    empty = _Controller({name: value for name, value in controller.values.items()
                         if name.split('_')[:2] in (['ATHB', 'MAT'], ['ATHB', 'MRT'], ['ATHB', 'RH'])})
    before = dict(empty.values)
    assert len(before) == 6
    hook(empty, CALLING_POINT)
    assert empty.values == {**before, **not_given}
    # After the programs, the ACCIS would not take its setpoints in the timestep
    late = _Controller({'RMOT': 21.0}, after_programs=[hook])
    with pytest.raises(RuntimeError, match='must run before the EMS programs'):
        hook(late, CALLING_POINT)


def test_the_hook_reports_the_setpoints_at_the_limits_of_their_range():
    pythermalcomfort_models()
    # Up to 25 °C, the cooling setpoint of the ATHB (0.5) is out of the range in July in Seville
    hook = ch.AthbSetpointHook(ZONES, temperature_range=(10.0, 25.0))
    heating, cooling = hook.operative_temperatures(50.0, 24.0)
    assert cooling == 25.0 and hook.saturated(heating, cooling)
    assert not ch.AthbSetpointHook(ZONES).saturated(*ch.AthbSetpointHook(ZONES).operative_temperatures(50.0, 24.0))
    values = {'RMOT': 24.0, 'ZoneTimeStep': 1 / STEPS, 'WarmupFlag': 0.0}
    for zone in ZONES:
        values.update({f'ATHB_MAT_{zone}': 26.0, f'ATHB_MRT_{zone}': 26.5, f'ATHB_RH_{zone}': 50.0})
    controller = _Controller(dict(values))
    for _ in range(3):
        hook(controller, CALLING_POINT)
    # The output of each timestep, and the hours out of the warm-up days
    assert all(controller.get(f'ATHB_saturated_{zone}') == pytest.approx(1 / STEPS) for zone in ZONES)
    assert hook.saturated_hours == {zone: pytest.approx(3 / STEPS) for zone in ZONES}
    warmup = _Controller(dict(values, WarmupFlag=1.0))
    hook(warmup, CALLING_POINT)
    assert warmup.get('ATHB_saturated_Block1_Zone1') == pytest.approx(1 / STEPS)
    assert hook.saturated_hours['Block1_Zone1'] == pytest.approx(3 / STEPS)
    # A warning at the end of the simulation, and none without saturated setpoints
    with pytest.warns(UserWarning, match=r'The setpoints of the ATHB were at a limit of temperature_range '
                                         r'\(10.0, 25.0\) °C .* in Block1_Zone1: 0.50 h, Block1_Zone2: 0.50 h'):
        hook.finish()
    hook.prepare()
    assert hook.saturated_hours == {}
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        hook.finish()
        within = ch.AthbSetpointHook(ZONES)
        within(_Controller(dict(values)), CALLING_POINT)
        assert within.saturated_hours == {}
        within.finish()


def test_the_set_hook_reports_the_setpoints_at_the_limits_of_their_range():
    # Task A6 of the review of 1.2.0 (finding A4-1 of v04), as task H4 for the ATHB: with 1.0 clo, 1.1 met and 0.1
    # m/s, the heating setpoint of the SET of 19 °C is 15.8 °C (40 % of relative humidity), out of a range from 16 °C
    pythermalcomfort_models()
    inputs = dict(met=1.1, clo=1.0, air_speed=0.1, temperature_range=(16.0, 40.0))
    values = {'ZoneTimeStep': 1 / STEPS, 'WarmupFlag': 0.0}
    for zone in ZONES:
        values.update({f'SET_RH_{zone}': 40.0, f'SET_MAT_{zone}': 20.0, f'SET_MRT_{zone}': 22.0})
    for method, tr_mode in (('table', 'equal_air'), ('bisection', 'equal_air'), ('bisection', 'zone')):
        hook = ch.SetSetpointHook(ZONES, 28.0, 19.0, method=method, tr_mode=tr_mode, **inputs)
        assert hook.saturated(*hook.operative_temperatures(40.0, 22.0))
        controller = _Controller(dict(values))
        for _ in range(3):
            hook(controller, CALLING_POINT)
        # The heating setpoint at the limit, also with tr_mode='zone', in which temperature_range is the range of the
        # setpoints of the thermostats (the decision of the author of 2026-11-18): the air temperature found is at the
        # lower limit of its range, 2·16 − 22 = 10 °C, with the mean radiant temperature of the zone (22 °C)
        heating, cooling = _given(controller, ZONES[0])
        assert heating == 16.0 and cooling < 40, (method, tr_mode)
        if tr_mode == 'zone':
            assert hook.inverted_temperatures(40.0, 22.0)[0] == 10.0
        # The output of each timestep, and the hours out of the warm-up days
        assert all(controller.get(f'SETsaturated_{zone}') == pytest.approx(1 / STEPS) for zone in ZONES)
        assert hook.saturated_hours == {zone: pytest.approx(3 / STEPS) for zone in ZONES}
        with pytest.warns(UserWarning, match=r'The setpoints of the SET were at a limit of temperature_range '
                                             r'\(16.0, 40.0\) °C .* in Block1_Zone1: 0.50 h, Block1_Zone2: 0.50 h '
                                             r'\(the outputs SETsaturated_<zone>\)'):
            hook.finish()
        hook.prepare()
        assert hook.saturated_hours == {}
    # In the warm-up days, the output and not the hours; a timestep without the values of the sensors of a zone has no
    # hours of it (the output is summed)
    hook = ch.SetSetpointHook(ZONES, 28.0, 19.0, method='bisection', **inputs)
    warmup = _Controller(dict(values, WarmupFlag=1.0))
    hook(warmup, CALLING_POINT)
    assert warmup.get(f'SETsaturated_{ZONES[0]}') == pytest.approx(1 / STEPS) and hook.saturated_hours == {}
    warmup.set(f'SET_RH_{ZONES[0]}', None)
    hook(warmup, CALLING_POINT)
    assert warmup.get(f'SETsaturated_{ZONES[0]}') == 0.0
    assert warmup.get(f'SETsaturated_{ZONES[1]}') == pytest.approx(1 / STEPS)
    # Within the range (from 10 °C, the default), none, and no warning
    within = ch.SetSetpointHook(ZONES, 28.0, 19.0, method='bisection', met=1.1, clo=1.0, air_speed=0.1)
    controller = _Controller(dict(values))
    within(controller, CALLING_POINT)
    assert controller.get(f'SETsaturated_{ZONES[0]}') == 0.0 and within.saturated_hours == {}
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        within.finish()


class _Exchange:
    """The functions of the API of EnergyPlus that tell the kind of simulation and the warm-up days."""

    def __init__(self, kind, warmup):
        self.kind, self.warmup = kind, warmup

    def kind_of_sim(self, state):
        return self.kind

    def warmup_flag(self, state):
        return self.warmup


def test_the_saturated_hours_are_those_of_the_run_period_out_of_the_warm_up_days(monkeypatch):
    # Finding A7 of the self-audit of 2026-11-11: the controller updates the built-in variable WarmupFlag only for the
    # EMS programs that read it (none in the models of the ACCIS without the outdoor metric of the custom model or the
    # limiter of the drift), so the hook takes the warm-up days and the kind of simulation from the API of EnergyPlus:
    # neither the warm-up days nor the sizing periods (kind_of_sim 1, the design days) count
    from types import SimpleNamespace

    monkeypatch.setattr(ch, 'athb_pmv', lambda *arguments, **keywords: 0.0)
    hook = ch.AthbSetpointHook(ZONES, temperature_range=(10.0, 25.0))
    # (the metabolic rate and the air speed of each zone too, since finding A4-2 of v04)
    monkeypatch.setattr(hook, 'operative_temperatures', lambda humidity, t_running_mean, *inputs: (20.0, 25.0))
    values = {'RMOT': 24.0, 'ZoneTimeStep': 1 / STEPS}
    for zone in ZONES:
        values.update({f'ATHB_MAT_{zone}': 26.0, f'ATHB_MRT_{zone}': 26.5, f'ATHB_RH_{zone}': 50.0})
    for kind, warmup, counted in ((3, True, 0), (1, False, 0), (1, True, 0), (2, False, 0), (3, False, 1)):
        controller = _Controller(dict(values))
        controller.api, controller.state = SimpleNamespace(exchange=_Exchange(kind, warmup)), object()
        assert controller.get('WarmupFlag') is None
        hook.prepare()
        hook(controller, CALLING_POINT)
        # The output of the timestep, in any case
        assert controller.get('ATHB_saturated_Block1_Zone1') == pytest.approx(1 / STEPS)
        assert hook.saturated_hours.get('Block1_Zone1', 0.0) == pytest.approx(counted / STEPS), (kind, warmup)


def test_the_hook_warns_out_of_the_ranges_of_the_pmv():
    # ISO 7730:2025, section 4: 0.8 to 4 met and a relative air speed up to 1 m/s
    from accim.constants import PMV_MET_RANGE

    assert PMV_MET_RANGE == (0.8, 4.0)
    for met in (0.5, 4.5):
        with pytest.warns(UserWarning, match=f'met is {met} met, out of the range of 0.8 to 4.0 met'):
            ch.AthbSetpointHook(ZONES, met=met)
    with pytest.warns(UserWarning, match='air_speed is 1.2 m/s, above the relative air speed of 1.0 m/s'):
        ch.AthbSetpointHook(ZONES, air_speed=1.2)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        for met, air_speed in ((0.8, 0.0), (4.0, 1.0), (1.1, 0.1)):
            ch.AthbSetpointHook(ZONES, met=met, air_speed=air_speed)
    # 1 met is 58.2 W/m2 times the body surface area of 1.8 m2 of EnergyPlus, about 104.8 W/person
    assert ch.MET_ACTIVITY_LEVEL == pytest.approx(104.76)


def test_the_hook_of_the_athb_reads_the_people_objects():
    # Finding A4-2 of v04: with met and air_speed None, the hook reads the activity level (W/person) and the air speed
    # of the People object of each zone in each timestep: met = activity / MET_ACTIVITY_LEVEL, and the relative air
    # speed of pythermalcomfort (v_relative, rounded to 3 decimals)
    pythermalcomfort_models()
    hook = ch.AthbSetpointHook(ZONES, met=None, air_speed=None)
    assert (hook.met, hook.air_speed) == (None, None) and 'met=None, air_speed=None' in repr(hook)
    conditions = {ZONES[0]: (26.0, 27.0, 55.0, 110.7), ZONES[1]: (22.0, 21.5, 40.0, 140.0)}
    values = {'RMOT': 21.0, 'ZoneTimeStep': 1 / STEPS}
    for zone, (air, radiant, humidity, activity) in conditions.items():
        values.update({f'ATHB_MAT_{zone}': air, f'ATHB_MRT_{zone}': radiant, f'ATHB_RH_{zone}': humidity,
                       f'ATHB_Act_{zone}': activity, f'ATHB_Vel_{zone}': 0.2})
    controller = _Controller(values)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        hook(controller, CALLING_POINT)
    for zone, (air, radiant, humidity, activity) in conditions.items():
        met = activity / ch.MET_ACTIVITY_LEVEL
        speed = ch.relative_air_speed(0.2, met)
        assert speed == round(0.2 + 0.3 * (met - 1), 3)
        fixed = ch.AthbSetpointHook([zone], met=met, air_speed=speed)
        assert _given(controller, zone) == fixed.operative_temperatures(humidity, 21.0)
        assert hook.operative_temperatures(humidity, 21.0, met, speed) == _given(controller, zone)
        assert controller.get(f'ATHB_PMV_{zone}') == ch.athb_pmv(air, radiant, speed, humidity, met, 21.0)
        assert controller.get(f'ATHB_met_{zone}') == ch.athb_met(met, 21.0)
        assert controller.get(f'ATHB_clo_{zone}') == ch.athb_clo(met, 21.0)
    assert ch.relative_air_speed(0.2, 0.9) == 0.2
    with pytest.raises(ValueError, match='The hook reads met from the People objects in each timestep'):
        hook.operative_temperatures(50.0, 21.0)
    # Only the metabolic rate: the relative air speed of the hook
    only_met = ch.AthbSetpointHook(ZONES, met=None)
    only_met(controller, CALLING_POINT)
    met = 110.7 / ch.MET_ACTIVITY_LEVEL
    assert _given(controller, ZONES[0]) == only_met.operative_temperatures(55.0, 21.0, met, 0.1)
    # An activity level of 0, or a sensor without a value: no setpoints of the hook in the zone in that timestep, and
    # no hours at a limit of the range (the output is summed)
    controller.set(f'ATHB_Act_{ZONES[0]}', 0.0)
    controller.set(f'ATHB_Vel_{ZONES[1]}', None)
    for zone in ZONES:
        controller.set(f'HookSetpoints_{zone}', 0.0)
        controller.set(f'ATHB_saturated_{zone}', 1 / STEPS)
    hook(controller, CALLING_POINT)
    for zone in ZONES:
        assert _given(controller, zone) is None and controller.get(f'ATHB_saturated_{zone}') == 0.0
    # Out of the ranges of ISO 7730, a warning of each zone, once (in each simulation)
    controller.set(f'ATHB_Act_{ZONES[0]}', 500.0)
    controller.set(f'ATHB_Vel_{ZONES[1]}', 0.2)
    with pytest.warns(UserWarning) as record:
        hook(controller, CALLING_POINT)
    messages = [str(item.message) for item in record]
    assert len(messages) == 2, messages
    assert re.match(r'met is 4\.77\d* met in the zone Block1_Zone1 \(its People object\), out of the range of 0\.8 '
                    r'to 4\.0 met', messages[0])
    assert re.match(r'air_speed is 1\.332 m/s in the zone Block1_Zone1 \(its People object\), above', messages[1])
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        hook(controller, CALLING_POINT)
    hook.prepare()
    with pytest.warns(UserWarning) as record:
        hook(controller, CALLING_POINT)
    assert [str(item.message)[:12] for item in record] == ['met is 4.772', 'air_speed is']


def test_the_arguments_of_the_hook_are_checked():
    for arguments, message in ((dict(zones=[]), 'zones must name at least one zone'),
                               (dict(athb_heating_setpoint=0.5), 'must be lower than athb_cooling_setpoint'),
                               (dict(met='1.1'), 'met must be a number'),
                               (dict(met=0), 'met must be greater than 0'),
                               (dict(air_speed=-0.1), 'air_speed must be between 0.0'),
                               (dict(clo='dynamic'), 'clo must be a number'),
                               (dict(tolerance_k=0), 'tolerance_k must be greater than 0'),
                               (dict(max_iterations=0), 'max_iterations must be a positive integer'),
                               (dict(temperature_range=(30, 10)), 'temperature_range must be')):
        values = dict(zones=['Z'])
        values.update(arguments)
        with pytest.raises(ValueError, match=message):
            ch.AthbSetpointHook(**values)


def test_the_hook_can_be_sent_to_the_processes_of_the_simulations():
    hook = ch.AthbSetpointHook(ZONES, athb_cooling_setpoint=0.4, clo=0.7)
    copy = pickle.loads(pickle.dumps(hook))
    assert (copy.zones, copy.athb_cooling_setpoint, copy.clo) == (ZONES, 0.4, 0.7)


def test_without_pythermalcomfort_the_athb_says_how_to_install_it(monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, 'pythermalcomfort', None)
    monkeypatch.setitem(sys.modules, 'pythermalcomfort.models', None)
    with pytest.raises(ImportError, match=r'pip install accim\[comfort\]'):
        ch.athb_pmv(25, 25, 0.1, 50, 1.1, 18)


# The model ---------------------------------------------------------------------------------------------------------

def _model(tmp_path, script_type='vrf_ac'):
    from accim.sim.accis import add_accis_to_idf, load_idf

    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    idf = load_idf(tmp_path / 'model.idf')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(idf, script_type=script_type, supply_air_temp_input_method='temperature difference',
                         output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                         setpoint_type='temperature', verbose=False)
    return idf


@needs_idd
def test_apply_athb_setpoints_prepares_the_model(tmp_path):
    idf = _model(tmp_path)
    hook = ch.apply_athb_setpoints(idf, athb_cooling_setpoint=0.4, met=1.2, output_frequencies=['timestep', 'hourly'])
    # The frequencies of the outputs of the model by default (task H4 of the review of 1.2.0): hourly, those of _model
    (tmp_path / 'default').mkdir()
    default = _model(tmp_path / 'default')
    ch.apply_athb_setpoints(default)
    for name in ch.zone_outputs('Block1_Zone1'):
        assert sorted(o.Reporting_Frequency for o in default.idfobjects['Output:Variable']
                      if o.Variable_Name == name) == ['Hourly']
    assert isinstance(hook, ch.AthbSetpointHook)
    assert sorted(hook.zones) == ZONES and (hook.athb_cooling_setpoint, hook.met) == (0.4, 1.2)
    sensors = {s.Name: s for s in idf.idfobjects['EnergyManagementSystem:Sensor']}
    declared = {str(name) for g in idf.idfobjects['EnergyManagementSystem:GlobalVariable']
                for name in g.fieldvalues[1:]}
    ems_outputs = {o.Name: o for o in idf.idfobjects['EnergyManagementSystem:OutputVariable']}
    requested = {(o.Variable_Name, o.Reporting_Frequency) for o in idf.idfobjects['Output:Variable']}
    for zone in ZONES:
        key = sensors[f'{zone}_OpT'].OutputVariable_or_OutputMeter_Index_Key_Name
        for prefix, variable in (('ATHB_MAT', 'Zone Mean Air Temperature'),
                                 ('ATHB_MRT', 'Zone Mean Radiant Temperature'),
                                 ('ATHB_RH', 'Zone Air Relative Humidity')):
            sensor = sensors[f'{prefix}_{zone}']
            assert (sensor.OutputVariable_or_OutputMeter_Index_Key_Name,
                    sensor.OutputVariable_or_OutputMeter_Name) == (key, variable)
        assert ch.zone_outputs(zone) == [f'ATHB_PMV_{zone}', f'ATHB_clo_{zone}', f'ATHB_met_{zone}',
                                         f'ATHB_saturated_{zone}']
        for name, units, kind in zip(ch.zone_outputs(zone), ('', 'clo', 'met', 'H'),
                                     ('Averaged', 'Averaged', 'Averaged', 'Summed')):
            assert name in declared
            output = ems_outputs[name]
            assert (output.EMS_Variable_Name, output.Type_of_Data_in_Variable, output.Update_Frequency,
                    output.Units) == (name, kind, 'ZoneTimestep', units)
            assert {(name, 'Timestep'), (name, 'Hourly')} <= requested
    with pytest.raises(ValueError, match='already has the setpoints of the ATHB'):
        ch.apply_athb_setpoints(idf)
    # The SET would set the same thermostats
    with pytest.raises(ValueError, match='already has the setpoints of the ATHB or of the SET'):
        ch.apply_set_setpoints(idf, set_cooling_setpoint=27, set_heating_setpoint=21, met=1.1, clo=0.5, air_speed=0.1)


@needs_idd
def test_apply_athb_setpoints_with_the_people_objects(tmp_path):
    # Finding A4-2 of v04: the sensors of the activity level and air velocity schedules of the People object of each
    # zone, ATHB_Act_<zone> and ATHB_Vel_<zone>
    idf = _model(tmp_path)
    hook = ch.apply_athb_setpoints(idf, met=None, air_speed=None)
    assert (hook.met, hook.air_speed) == (None, None)
    sensors = {s.Name: (s.OutputVariable_or_OutputMeter_Index_Key_Name, s.OutputVariable_or_OutputMeter_Name)
               for s in idf.idfobjects['EnergyManagementSystem:Sensor']}
    people = {p.Zone_or_ZoneList_or_Space_or_SpaceList_Name: p for p in idf.idfobjects['People']}
    for zone in ZONES:
        occupants = people[zone.replace('_', ':')]
        assert sensors[f'ATHB_Act_{zone}'] == (occupants.Activity_Level_Schedule_Name, 'Schedule Value')
        assert sensors[f'ATHB_Vel_{zone}'] == (occupants.Air_Velocity_Schedule_Name, 'Schedule Value')
        assert hook.people[zone]['activity'] == occupants.Activity_Level_Schedule_Name
    # Only the metabolic rate
    (tmp_path / 'met').mkdir()
    idf = _model(tmp_path / 'met')
    ch.apply_athb_setpoints(idf, met=None)
    names = {s.Name for s in idf.idfobjects['EnergyManagementSystem:Sensor']}
    assert {f'ATHB_Act_{zone}' for zone in ZONES} <= names and not any(name.startswith('ATHB_Vel') for name in names)
    # Without the schedule that the hook reads, before the model changes
    (tmp_path / 'none').mkdir()
    idf = _model(tmp_path / 'none')
    idf.idfobjects['People'][0].Air_Velocity_Schedule_Name = ''
    counts = len(idf.idfobjects['EnergyManagementSystem:Sensor'])
    with pytest.raises(ValueError, match='have no Air Velocity Schedule Name, which the hook of the ATHB need'):
        ch.apply_athb_setpoints(idf, air_speed=None)
    assert len(idf.idfobjects['EnergyManagementSystem:Sensor']) == counts
    # The hook of the SET would set the same thermostats
    (tmp_path / 'set').mkdir()
    idf = _model(tmp_path / 'set')
    ch.apply_athb_setpoints(idf, met=None)
    with pytest.raises(ValueError, match='already has the setpoints of the ATHB or of the SET'):
        ch.apply_set_setpoints(idf, set_cooling_setpoint=27, set_heating_setpoint=21, met=1.1, clo=0.5, air_speed=0.1)


@needs_idd
def test_apply_athb_setpoints_needs_the_accis(tmp_path):
    from accim.sim.accis import load_idf

    # In mixed mode, the hooks prepare the models too since 2026-11-24 (the tests of mixed mode below)
    shutil.copy(SAMPLE_IDF, tmp_path / 'input.idf')
    with pytest.raises(ValueError, match='need the ACCIS of accim 1.0.0 or later'):
        ch.apply_athb_setpoints(load_idf(tmp_path / 'input.idf'))


def test_run_ep_runs_the_hooks_with_the_api_backend_only(tmp_path, monkeypatch):
    from accim.run import run_ep

    monkeypatch.chdir(tmp_path)
    with pytest.raises(NotImplementedError, match=r"hooks need run_ep\(backend='api'\)"):
        run_ep(only_accim_idfs=False, confirm=True, energyplus_version='auto', backend='ems',
               hooks=[ch.AthbSetpointHook(['Z'])])


def test_run_ep_runs_the_hooks_of_the_setpoints_before_the_programs(tmp_path, monkeypatch):
    import accim.sim.energyplus_api as energyplus_api
    from accim.run import run_ep

    calls = {}

    def fake_run_simulations(jobs, processes=2, **kwargs):
        calls.update(kwargs)
        return []

    def other_hook(controller, calling_point):
        return None

    monkeypatch.setattr(energyplus_api, 'run_simulations', fake_run_simulations)
    monkeypatch.chdir(tmp_path)
    hook = ch.AthbSetpointHook(['Z'])
    run_ep(only_accim_idfs=False, confirm=True, backend='api', hooks=[hook, other_hook])
    assert calls == {'before_programs': [hook], 'after_programs': [other_hook]}


def _program_lines(idf, name):
    program = idf.getobject('EnergyManagementSystem:Program', name)
    return None if program is None else [str(value).strip() for value in program.fieldvalues[2:]]


def _hook_run_lines(idf, zone):
    """The lines of RunACCIS_<zone> of a model prepared for a hook, without that of the program that tells that the hook
    is missing (accim.sim.ems.hook_setpoints.set_missing_hook_code), which one zone runs, right after SetAST."""
    lines = {name: _program_lines(idf, f'RunACCIS_{name}') for name in ZONES}
    with_program = [name for name in ZONES if 'run WarnMissingHook' in lines[name]]
    assert len(with_program) == 1
    assert lines[with_program[0]][lines[with_program[0]].index('run SetAST') + 1] == 'run WarnMissingHook'
    return [line for line in lines[zone] if line != 'run WarnMissingHook']


@needs_idd
def test_the_hooks_give_their_setpoints_to_the_accis_right_after_setast(tmp_path):
    from accim.sim.accis import modify_accis
    from accim.sim.ems import hook_setpoints as hs

    # The minimum and maximum of the setpoints given before the hook, and after it
    before = _model(tmp_path)
    modify_accis(before, heating_setpoint_minimum=21.0, cooling_setpoint_maximum=26.0)
    ch.apply_athb_setpoints(before)
    (tmp_path / 'after').mkdir()
    after = _model(tmp_path / 'after')
    # By bisection, the hook calculates nothing when it is made (pythermalcomfort.models is not needed)
    ch.apply_set_setpoints(after, set_cooling_setpoint=27, set_heating_setpoint=21, met=1.1, clo=0.5, air_speed=0.1,
                           method='bisection')
    modify_accis(after, heating_setpoint_minimum=21.0, cooling_setpoint_maximum=26.0)
    for idf in (before, after):
        assert sorted(hs.hook_zones(idf)) == ZONES
        declared = {str(name).upper() for g in idf.idfobjects['EnergyManagementSystem:GlobalVariable']
                    for name in g.fieldvalues[1:]}
        for zone in ZONES:
            assert _program_lines(idf, f'ApplyHookSetpoints_{zone}') == hs.program_lines(zone)
            assert {name.upper() for name in hs.zone_variables(zone)} <= declared
            # The setpoints of the hook replace those of SetAST, and the minimum and maximum bound them, with and
            # without the tolerance (after SetASTnoTol, finding B5-1 of the review of 1.2.0)
            run = _hook_run_lines(idf, zone)
            position = run.index('run SetAST')
            assert run[position + 1:position + 4] == [f'run ApplyHookSetpoints_{zone}', 'run SetASTnoTol',
                                                      f'run ApplySetpointLimits_{zone}']
        assert sorted(_program_lines(idf, 'InitHookSetpoints')) == sorted(
            hs.init_program_lines(ZONES) + ['set HookMissing = 0'])
        manager = idf.getobject('EnergyManagementSystem:ProgramCallingManager', 'InitHookSetpoints')
        assert (manager.EnergyPlus_Model_Calling_Point, manager.Program_Name_1) == ('BeginNewEnvironment',
                                                                                     'InitHookSetpoints')
    # Written again, the objects are not repeated
    counts = {kind: len(before.idfobjects[kind]) for kind in ('EnergyManagementSystem:Program',
                                                             'EnergyManagementSystem:GlobalVariable',
                                                             'EnergyManagementSystem:ProgramCallingManager')}
    hs.set_hook_setpoints_code(before, ZONES)
    assert {kind: len(before.idfobjects[kind]) for kind in counts} == counts
    assert _program_lines(before, f'RunACCIS_{ZONES[0]}').count(f'run ApplyHookSetpoints_{ZONES[0]}') == 1


def _hook_erl(**arguments):
    """The programs of the ACCIS of one zone, Zone1 (INT EN16798, category II, comfort mode 3, a tolerance of the
    setpoints of 0.1 and full air-conditioning, with the long-term discomfort of C2), with the program that gives the
    setpoints of a hook to the zone and, with a minimum or a maximum, the program of the setpoint limits after
    SetASTnoTol, at the beginning of an environment; compiled by the Erl interpreter."""
    from types import SimpleNamespace

    from accim.sim.ems import hook_setpoints as hs, long_term_discomfort as ltd, setpoint_limits as sl
    from accim.sim.ems.erl import ErlProgramSet, variables_in_programs
    from accim.sim.ems.inputs import input_lines, input_values
    from accim.sim.ems.programs import accis_programs

    model = SimpleNamespace(ems_names=['Zone1'], ems_zones=['Zone1'], is_mixed_mode=False, windows=[],
                            window_zones=[])
    programs = dict(accis_programs(model))
    values = input_values(dict(dict(comfort_standard=1, category=2, comfort_mode=3, setpoint_tolerance=0.1),
                               **arguments))
    programs['SetInputData_Zone1'] = input_lines(values, mixed_mode=False)
    programs['ApplyHookSetpoints_Zone1'] = hs.program_lines('Zone1')
    programs['InitHookSetpoints'] = hs.init_program_lines(['Zone1'])
    programs['CountLongTermDiscomfort_Zone1'] = ltd.zone_lines('Zone1')
    run = list(programs['RunACCIS_Zone1'])
    run.insert(run.index('run SetAST') + 1, 'run ApplyHookSetpoints_Zone1')
    minimum, maximum = (values.get(name) is not None for name in sl.INPUTS)
    if minimum or maximum:
        programs['ApplySetpointLimits_Zone1'] = sl.limit_program_lines(minimum, maximum)
        run.insert(run.index('run SetASTnoTol') + 1, 'run ApplySetpointLimits_Zone1')
    run.insert(run.index('run CountHoursNoApp_Zone1') + 1, 'run CountLongTermDiscomfort_Zone1')
    programs['RunACCIS_Zone1'] = run
    erl = ErlProgramSet(programs, global_variables=set().union(*variables_in_programs(programs).values()))
    erl.strict = True
    erl.run('InitASTvariables')
    erl.run('InitHookSetpoints')
    return erl


def _hook_timestep(erl, setpoints=None, operative=26.5, occupants=1.0, outdoor=20.0):
    """A timestep of the ACCIS of Zone1 in which a hook gives it some setpoints (heating, cooling), or none."""
    for name, value in dict(RMOT=outdoor, PMOT=outdoor, DayOfYear=180.0, CurrentTime=12.0, ZoneTimeStep=0.25,
                            Zone1_OpT=operative, Occ_count_Zone1=occupants).items():
        erl.set(name, value)
    if setpoints is not None:
        erl.set('HookAHST_Zone1', setpoints[0])
        erl.set('HookACST_Zone1', setpoints[1])
        erl.set('HookSetpoints_Zone1', 1.0)
    erl.run('RunACCIS_Zone1')
    return {name: erl.get(name) for name in (
        'AHST_Act_Zone1', 'ACST_Act_Zone1', 'AHSTnoTol_Zone1', 'ACSTnoTol_Zone1', 'roundedAHST_Zone1',
        'roundedACST_Zone1', 'ComfHoursNoApp_Zone1', 'OccDiscomfHoursNoApp_Zone1', 'DiscomfAppHotHours_Zone1',
        'HoursAboveUpperLimit_Zone1', 'DegreeHoursAboveUpperLimit_Zone1', 'HookSetpoints_Zone1')}


def test_the_accis_follows_the_setpoints_of_the_hook():
    erl = _hook_erl()
    # Without the hook: the setpoints of INT EN16798, category II (28.4 and 21.4 °C without the tolerance with a
    # running mean of 20 °C), within which 26.5 °C is comfortable
    adaptive = _hook_timestep(erl)
    assert (adaptive['ACSTnoTol_Zone1'], adaptive['AHSTnoTol_Zone1']) == pytest.approx((28.4, 21.4))
    assert adaptive['ACST_Act_Zone1'] == pytest.approx(28.3) and adaptive['ComfHoursNoApp_Zone1'] == 0.25
    # With the setpoints 22 and 26 °C of a hook: the thermostats get them with the tolerance, the setpoints without it
    # are those of the hook, and the hour counters (also those of C2) follow them
    hooked = _hook_timestep(erl, setpoints=(22.0, 26.0))
    assert (hooked['AHST_Act_Zone1'], hooked['ACST_Act_Zone1']) == pytest.approx((22.1, 25.9))
    assert (hooked['AHSTnoTol_Zone1'], hooked['ACSTnoTol_Zone1']) == pytest.approx((22.0, 26.0))
    # Rounded as the setpoints of SetAST (those with the tolerance; the cooling one downwards, strictly)
    assert (hooked['roundedAHST_Zone1'], hooked['roundedACST_Zone1']) == pytest.approx((22.1, 25.8999))
    assert hooked['ComfHoursNoApp_Zone1'] == 0 and hooked['OccDiscomfHoursNoApp_Zone1'] == 0.25
    assert hooked['DiscomfAppHotHours_Zone1'] == 0.25
    assert hooked['HoursAboveUpperLimit_Zone1'] == 0.25
    assert hooked['DegreeHoursAboveUpperLimit_Zone1'] == pytest.approx(0.5 * 0.25)
    # The flag is used once: in the next timestep without the hook, the setpoints are those of the ACCIS again
    assert hooked['HookSetpoints_Zone1'] == 0
    assert _hook_timestep(erl) == adaptive


def test_the_minimum_and_maximum_bound_the_setpoints_of_the_hook():
    erl = _hook_erl(heating_setpoint_minimum=23.0, cooling_setpoint_maximum=25.0)
    hooked = _hook_timestep(erl, setpoints=(22.0, 26.0))
    # Without the tolerance, exactly the minimum and the maximum (findings B5-1 and B5-2); the thermostats get them with
    # the tolerance (0.1 K), as the setpoints of the hook (finding A19 of the self-audit of 2026-11-11)
    assert (hooked['AHST_Act_Zone1'], hooked['ACST_Act_Zone1']) == (23.0 + 0.1, 25.0 + -0.1)
    assert (hooked['AHSTnoTol_Zone1'], hooked['ACSTnoTol_Zone1']) == (23.0, 25.0)


# Mixed mode (decision of the author of 2026-11-24, ``notes/decisions.md``) ------------------------------------------

@needs_idd
def test_the_hooks_prepare_the_models_in_mixed_mode(tmp_path):
    from accim.sim.ems import hook_setpoints as hs

    idf = _model(tmp_path, script_type='vrf_mm')
    hook = ch.apply_set_setpoints(idf, set_cooling_setpoint=27, set_heating_setpoint=21, met=1.1, clo=0.5,
                                  air_speed=0.1, method='bisection')
    assert sorted(hook.zones) == ZONES
    declared = {str(name).upper() for g in idf.idfobjects['EnergyManagementSystem:GlobalVariable']
                for name in g.fieldvalues[1:]}
    for zone in ZONES:
        # The program of the setpoints tells that of the ventilation setpoint whether the hook gave them, and the
        # latter runs right after SetVST
        assert _program_lines(idf, f'ApplyHookSetpoints_{zone}') == hs.program_lines(zone, mixed_mode=True)
        assert _program_lines(idf, f'ApplyHookVST_{zone}') == hs.ventilation_program_lines(zone)
        assert f'HookVST_{zone}'.upper() in declared
        run = _hook_run_lines(idf, zone)
        assert run[run.index('run SetAST') + 1] == f'run ApplyHookSetpoints_{zone}'
        assert run[run.index('run SetVST') + 1] == f'run ApplyHookVST_{zone}'
    assert sorted(_program_lines(idf, 'InitHookSetpoints')) == sorted(
        hs.init_program_lines(ZONES, mixed_mode=True) + ['set HookMissing = 0'])
    # Written again, the objects are not repeated
    counts = {kind: len(idf.idfobjects[kind]) for kind in ('EnergyManagementSystem:Program',
                                                          'EnergyManagementSystem:GlobalVariable')}
    hs.set_hook_setpoints_code(idf, ZONES)
    assert {kind: len(idf.idfobjects[kind]) for kind in counts} == counts
    assert _program_lines(idf, f'RunACCIS_{ZONES[0]}').count(f'run ApplyHookVST_{ZONES[0]}') == 1
    # With full air-conditioning, the programs are those of before: no program of the ventilation setpoint
    (tmp_path / 'ac').mkdir()
    other = _model(tmp_path / 'ac')
    ch.apply_set_setpoints(other, set_cooling_setpoint=27, set_heating_setpoint=21, met=1.1, clo=0.5, air_speed=0.1,
                           method='bisection')
    for zone in ZONES:
        assert _program_lines(other, f'ApplyHookVST_{zone}') is None
        assert _program_lines(other, f'ApplyHookSetpoints_{zone}') == hs.program_lines(zone)
        assert 'HookVST' not in ' '.join(_program_lines(other, 'InitHookSetpoints'))


def _mixed_mode_erl(ventilation_control):
    """The programs of the ACCIS of one zone, Zone1, in mixed mode (INT EN16798, category II, comfort mode 3, a
    tolerance of the setpoints of 0.1, HVAC mode 2, no offsets and no limits of the outdoor temperature and the wind
    that matter), with the programs that give the setpoints of a hook and its ventilation setpoint to the zone, at the
    beginning of an environment; compiled by the Erl interpreter."""
    from types import SimpleNamespace

    from accim.sim.ems import hook_setpoints as hs
    from accim.sim.ems.erl import ErlProgramSet, variables_in_programs
    from accim.sim.ems.inputs import input_lines, input_values
    from accim.sim.ems.programs import accis_programs

    model = SimpleNamespace(ems_names=['Zone1'], ems_zones=['Zone1'], is_mixed_mode=True, windows=[], window_zones=[],
                            script_type='vrf_mm')
    programs = dict(accis_programs(model))
    values = input_values(dict(comfort_standard=1, category=2, comfort_mode=3, setpoint_tolerance=0.1, hvac_mode=2,
                               ventilation_control=ventilation_control, ventilation_setpoint_offset=0,
                               min_outdoor_temp_offset=50, max_wind_speed=50))
    programs['SetInputData_Zone1'] = input_lines(values, mixed_mode=True)
    programs['ApplyHookSetpoints_Zone1'] = hs.program_lines('Zone1', mixed_mode=True)
    programs['ApplyHookVST_Zone1'] = hs.ventilation_program_lines('Zone1')
    programs['InitHookSetpoints'] = hs.init_program_lines(['Zone1'], mixed_mode=True)
    run = list(programs['RunACCIS_Zone1'])
    run.insert(run.index('run SetAST') + 1, 'run ApplyHookSetpoints_Zone1')
    run.insert(run.index('run SetVST') + 1, 'run ApplyHookVST_Zone1')
    programs['RunACCIS_Zone1'] = run
    erl = ErlProgramSet(programs, global_variables=set().union(*variables_in_programs(programs).values()))
    erl.strict = True
    erl.run('InitASTvariables')
    erl.run('InitHookSetpoints')
    return erl


def _mixed_mode_timestep(erl, setpoints=None, operative=25.0, cooling_coil=0.0):
    """A timestep of the ACCIS of Zone1 in mixed mode, occupied, with 20 °C outdoors and a running mean of 20 °C, in
    which a hook gives it some setpoints (heating, cooling), or none."""
    for name, value in dict(RMOT=20.0, PMOT=20.0, DayOfYear=180.0, CurrentTime=12.0, ZoneTimeStep=0.25,
                            Zone1_OpT=operative, Occ_count_Zone1=1.0, Zone1_CoolCoil=cooling_coil, Zone1_HeatCoil=0.0,
                            Zone1_WindSpeed=2.0, Zone1_OutT=20.0, DesignDay=0.0).items():
        erl.set(name, value)
    if setpoints is not None:
        erl.set('HookAHST_Zone1', setpoints[0])
        erl.set('HookACST_Zone1', setpoints[1])
        erl.set('HookSetpoints_Zone1', 1.0)
    erl.run('RunACCIS_Zone1')
    return erl.get('VST'), erl.get('Ventilates_HVACmode2_Zone1')


@pytest.mark.parametrize('ventilation_control', [0, 2])
def test_the_windows_of_mixed_mode_follow_the_setpoints_of_the_hook(ventilation_control):
    erl = _mixed_mode_erl(ventilation_control)
    # Without the hook: the ventilation setpoint is the comfort temperature of INT EN16798 (0.33·20 + 18.8 = 25.4 °C),
    # so a zone at 25 °C does not ventilate
    assert _mixed_mode_timestep(erl) == (pytest.approx(25.4), 0)
    # With the setpoints 22 and 26 °C of a hook: the midpoint of the setpoints of the thermostats (22.1 and 25.9 °C,
    # with the tolerance), above which the zone ventilates while its HVAC system is off...
    assert _mixed_mode_timestep(erl, setpoints=(22.0, 26.0)) == (pytest.approx(24.0, abs=1e-3), 1)
    # ... and not while it cools, nor above the cooling setpoint of the hook
    assert _mixed_mode_timestep(erl, setpoints=(22.0, 26.0), cooling_coil=500.0)[1] == 0
    assert _mixed_mode_timestep(erl, setpoints=(22.0, 26.0), operative=26.5)[1] == 0
    # In the next timestep without the hook, the ventilation setpoint is that of the ACCIS again
    assert _mixed_mode_timestep(erl) == (pytest.approx(25.4), 0)


@pytest.mark.parametrize('ventilation_control', [1, 3])
def test_the_ventilation_setpoint_of_the_heating_setpoint_is_that_of_the_hook(ventilation_control):
    # With the ventilation controls 1 and 3, SetVST takes the heating setpoint of the zone, which is that of the hook
    erl = _mixed_mode_erl(ventilation_control)
    assert _mixed_mode_timestep(erl) == (pytest.approx(21.5, abs=1e-3), 1)
    assert _mixed_mode_timestep(erl, setpoints=(22.0, 26.0)) == (pytest.approx(22.1), 1)
    assert _mixed_mode_timestep(erl, setpoints=(22.0, 26.0), operative=22.05)[1] == 0


# The PMV of Fanger as temperature setpoints (decision of the author of 2026-11-24) ----------------------------------

def test_the_pmv_of_pythermalcomfort():
    pmv_ppd_iso = pythermalcomfort_models().pmv_ppd_iso
    for air, radiant, speed, humidity, met, clo in ((25, 25, 0.1, 50, 1.1, 0.5), (22, 24, 0.3, 40, 1.2, 1.0),
                                                     (28, 27, 0.8, 60, 1.0, 0.4)):
        expected = float(pmv_ppd_iso(tdb=air, tr=radiant, vr=speed, rh=humidity, met=met, clo=clo,
                                     limit_inputs=False, round_output=False).pmv)
        assert ch.fanger_pmv(air, radiant, speed, humidity, met, clo) == expected
    assert ch.fanger_pmv(np.array([20.0, 28.0]), 25.0, 0.1, 50, 1.1, 0.5).shape == (2,)


def test_the_bisection_of_the_pmv_brackets_its_setpoints():
    pythermalcomfort_models()
    hook = ch.PmvSetpointHook(['Z'], met=1.1, clo=0.5, air_speed=0.1, tr_mode='equal_air')
    assert (hook.pmv_heating_setpoint, hook.pmv_cooling_setpoint) == (-0.5, 0.5)
    assert hook.method == 'bisection' and hook.table is None and hook.temperature_range == (10.0, 30.0)
    for humidity in (30, 50, 70):
        heating, cooling = hook.operative_temperatures(humidity)
        assert 10 < heating < cooling < 30
        # The PMV grows with the operative temperature, and the setpoint is the middle of an interval of 0.05 K or
        # less in which it crosses the setpoint of the PMV
        for temperature, target in ((heating, -0.5), (cooling, 0.5)):
            below = hook.zone_pmv(temperature - 0.03, temperature - 0.03, humidity)
            above = hook.zone_pmv(temperature + 0.03, temperature + 0.03, humidity)
            assert below <= target <= above
    # With the mean radiant temperature of the zone, the unknown is the air temperature, and the setpoints are the
    # operative temperatures
    zone = ch.PmvSetpointHook(['Z'], met=1.1, clo=0.5, air_speed=0.1)
    assert zone.tr_mode == 'zone'
    for operative, target in zip(zone.operative_temperatures(50, 27.0), (-0.5, 0.5)):
        air = 2 * operative - 27.0
        assert zone.zone_pmv(air - 0.03, 27.0, 50) <= target <= zone.zone_pmv(air + 0.03, 27.0, 50)
    wide = ch.PmvSetpointHook(['Z'], pmv_cooling_setpoint=9, pmv_heating_setpoint=-9, met=1.1, clo=0.5,
                              air_speed=0.1, tr_mode='equal_air')
    assert wide.operative_temperatures(50) == (10.0, 30.0) and wide.saturated(10.0, 30.0)


def test_the_pmv_hook_sets_the_setpoints_and_its_outputs():
    pythermalcomfort_models()
    hook = ch.PmvSetpointHook(ZONES, met=1.1, clo=0.5, air_speed=0.1)
    controller = _Controller({'SET_RH_Block1_Zone1': 55.0, 'SET_MAT_Block1_Zone1': 25.5, 'SET_MRT_Block1_Zone1': 26.5,
                              'SET_RH_Block1_Zone2': 35.5, 'ZoneTimeStep': 0.25})
    hook(controller, CALLING_POINT)
    assert _given(controller, 'Block1_Zone1') == hook.operative_temperatures(55.0, 26.5)
    # Without the mean radiant temperature of the zone, it gives no setpoints (and tells the EMS so)
    assert _given(controller, 'Block1_Zone2') is None and controller.get('HookSetpoints_Block1_Zone2') == -1
    # The PMV of the zone, with the relative air speed, in its own output (not in that of the SET)
    assert controller.get('HookPMV_Block1_Zone1') == ch.fanger_pmv(25.5, 26.5, ch.relative_air_speed(0.1, 1.1), 55.0,
                                                                    1.1, 0.5)
    assert controller.get('SET_Block1_Zone1') is None
    # Nor the outputs of the setpoints of the SET, which are of the hooks of the SET (the setpoints of this one are
    # those of the PMV)
    assert not [name for name in controller.values if name.startswith(('SET_H_SP', 'SET_C_SP'))]
    # Nor the inputs of its index as it used them, but for the relative humidity that every hook reports
    assert sorted(name for name in controller.values if name.startswith('HOOK') and 'PMV' not in name) == [
        'HOOKACST_BLOCK1_ZONE1', 'HOOKAHST_BLOCK1_ZONE1', 'HOOKRH_BLOCK1_ZONE1', 'HOOKRH_BLOCK1_ZONE2',
        'HOOKSETPOINTS_BLOCK1_ZONE1', 'HOOKSETPOINTS_BLOCK1_ZONE2']
    assert _set_inputs(controller, 'Block1_Zone1') == [None] * 7
    assert controller.get('HookPMVsaturated_Block1_Zone1') == 0.0
    # With the inputs of the People objects (the default)
    people = ch.PmvSetpointHook(['Block1_Zone1'])
    controller = _Controller({'SET_RH_Block1_Zone1': 55.0, 'SET_MAT_Block1_Zone1': 25.5, 'SET_MRT_Block1_Zone1': 26.5,
                              'SET_Act_Block1_Zone1': 110.7, 'SET_Clo_Block1_Zone1': 1.0,
                              'SET_Vel_Block1_Zone1': 0.137, 'ZoneTimeStep': 0.25})
    people(controller, CALLING_POINT)
    met = 110.7 / ch.MET_ACTIVITY_LEVEL
    assert _given(controller, 'Block1_Zone1') == people.operative_temperatures(55.0, 26.5, met, 1.0, 0.137)
    assert controller.get('HookPMV_Block1_Zone1') == people.zone_pmv(25.5, 26.5, 55.0, met, 1.0, 0.137)
    # The setpoints at a limit of the range are reported, and the hook warns of them after the simulation
    narrow = ch.PmvSetpointHook(['Block1_Zone1'], met=1.1, clo=0.5, air_speed=0.1, temperature_range=(25.0, 26.0))
    narrow(controller, CALLING_POINT)
    assert controller.get('HookPMVsaturated_Block1_Zone1') == 0.25
    narrow.saturated_hours = {'Block1_Zone1': 0.25}
    with pytest.warns(UserWarning, match='The setpoints of the PMV were at a limit'):
        narrow.finish()
    with pytest.raises(ValueError, match='must be lower than pmv_cooling_setpoint'):
        ch.PmvSetpointHook(['Z'], pmv_cooling_setpoint=0.5, pmv_heating_setpoint=0.5)
    with pytest.warns(UserWarning, match='ISO 7730'):
        ch.PmvSetpointHook(['Z'], met=0.5, clo=0.5, air_speed=0.1)
    copy = pickle.loads(pickle.dumps(hook))
    assert isinstance(copy, ch.PmvSetpointHook) and copy.pmv_cooling_setpoint == 0.5 and copy.zones == ZONES
    # With the air speed itself, as the Fanger model of EnergyPlus, instead of the relative one
    still = ch.PmvSetpointHook(['Z'], met=1.2, clo=0.5, air_speed=0.2, relative_air_speed=False)
    assert still.zone_pmv(25.0, 25.0, 50.0) == ch.fanger_pmv(25.0, 25.0, 0.2, 50.0, 1.2, 0.5)
    assert hook.relative_air_speed and still.zone_pmv(25.0, 25.0, 50.0) > ch.fanger_pmv(
        25.0, 25.0, ch.relative_air_speed(0.2, 1.2), 50.0, 1.2, 0.5)
    with pytest.raises(ValueError, match='relative_air_speed must be True or False'):
        ch.PmvSetpointHook(['Z'], relative_air_speed=1)


def test_the_pmv_of_the_results_of_a_simulation():
    pythermalcomfort_models()
    # The PMV of each row of the results, with the inputs of the hook: set_of_results with a hook of the PMV
    results = pd.DataFrame({'BLOCK1:ZONE1:Zone Mean Air Temperature [C](Hourly)': [25.5, 21.0, np.nan],
                            'BLOCK1:ZONE1:Zone Mean Radiant Temperature [C](Hourly)': [26.5, 22.0, 24.0],
                            'BLOCK1:ZONE1:Zone Air Relative Humidity [%](Hourly)': [55.0, 40.0, 50.0]})
    hook = ch.PmvSetpointHook(['Block1_Zone1'], met=1.1, clo=0.5, air_speed=0.1)
    found = ch.set_of_results(results, hook)
    assert list(found.columns) == ['HookPMV_Block1_Zone1']
    assert found['HookPMV_Block1_Zone1'][:2].tolist() == pytest.approx(
        [hook.zone_pmv(25.5, 26.5, 55.0), hook.zone_pmv(21.0, 22.0, 40.0)])
    assert np.isnan(found['HookPMV_Block1_Zone1'][2])
    # And that of a hook of the SET is still its SET
    set_hook = ch.SetSetpointHook(['Block1_Zone1'], set_cooling_setpoint=27.0, set_heating_setpoint=21.0, met=1.1,
                                  clo=0.5, air_speed=0.1, method='bisection')
    assert list(ch.set_of_results(results, set_hook).columns) == ['SET_Block1_Zone1']


@needs_idd
@pytest.mark.parametrize('script_type', ['vrf_ac', 'vrf_mm'])
def test_apply_pmv_hook_setpoints_prepares_the_model(tmp_path, script_type):
    idf = _model(tmp_path, script_type=script_type)
    hook = ch.apply_pmv_hook_setpoints(idf)
    assert isinstance(hook, ch.PmvSetpointHook) and sorted(hook.zones) == ZONES and hook.tr_mode == 'zone'
    assert hook.keys == {'Block1_Zone1': 'Block1:Zone1', 'Block1_Zone2': 'Block1:Zone2'}
    assert (hook.met, hook.clo, hook.air_speed) == (None, None, None) and sorted(hook.people) == ZONES
    sensors = {s.Name for s in idf.idfobjects['EnergyManagementSystem:Sensor']}
    ems_outputs = {o.Name: o for o in idf.idfobjects['EnergyManagementSystem:OutputVariable']}
    requested = {(o.Key_Value, o.Variable_Name, o.Reporting_Frequency) for o in idf.idfobjects['Output:Variable']}
    for zone in ZONES:
        # The sensors of the hooks of the SET, with those of the schedules of the People objects
        assert {f'{prefix}_{zone}' for prefix in ('SET_MAT', 'SET_MRT', 'SET_RH', 'SET_Act', 'SET_Clo',
                                                  'SET_Vel')} <= sensors
        pmv, saturated = (ems_outputs[name] for name in ch.pmv_hook_zone_outputs(zone))
        assert (pmv.Name, pmv.Type_of_Data_in_Variable) == (f'HookPMV_{zone}', 'Averaged')
        assert (saturated.Name, saturated.Type_of_Data_in_Variable, saturated.Units) == (f'HookPMVsaturated_{zone}',
                                                                                         'Summed', 'H')
        assert ('*', f'HookPMV_{zone}', 'Hourly') in requested
        assert (hook.keys[zone], 'Zone Mean Radiant Temperature', 'Hourly') in requested
        assert f'SET_{zone}' not in ems_outputs
        assert not [name for name in ems_outputs if name.startswith(('SET Heating', 'SET Cooling', 'SET Input'))]
        assert [name for name in ems_outputs if name.startswith('Hook') and 'PMV' not in name
                and name.endswith(zone)] == [f'HookRH_{zone}']
        assert (_program_lines(idf, f'ApplyHookVST_{zone}') is not None) == (script_type == 'vrf_mm')
    # The hooks of the SET and of the ATHB would set the same thermostats
    with pytest.raises(ValueError, match='already has the setpoints of the ATHB or of the SET'):
        ch.apply_set_setpoints(idf, set_cooling_setpoint=27, set_heating_setpoint=21, met=1.1, clo=0.5, air_speed=0.1)
    with pytest.raises(ValueError, match='already has the setpoints of the ATHB or of the SET'):
        ch.apply_pmv_hook_setpoints(idf)


# EnergyPlus ---------------------------------------------------------------------------------------------------------

def _energyplus_with_api():
    folder = find_energyplus('25.1', required=False)
    ready = folder is not None and (folder / 'pyenergyplus').is_dir() and SAMPLE_IDF.exists() and EPW.exists()
    return folder if ready else None


needs_energyplus = pytest.mark.skipif(
    _energyplus_with_api() is None,
    reason='needs EnergyPlus 25.1 (with its Python API) and the sample files of the repository')
STEPS = 6


def _copy_sensors(idf, prefix, names=('MAT', 'MRT', 'RH')):
    """Add to a model, for each zone, a program that copies the values that the sensors ``<prefix>_<name>_<zone>`` of a
    hook read at the beginning of each timestep (``BeginTimestepBeforePredictor``) into the reported variables
    ``Copy<name>_<zone>``, at timestep frequency (as test_the_set_setpoints_by_bisection_in_energyplus does). The
    relative humidity that a sensor reads is not always the output of the previous row: see
    test_the_athb_setpoints_in_energyplus."""
    from accim.sim.ems.programs import add_program

    for zone in ZONES:
        copies = [f'Copy{name}_{zone}' for name in names]
        idf.newidfobject('EnergyManagementSystem:GlobalVariable',
                         **{f'Erl_Variable_{n}_Name': copy for n, copy in enumerate(copies, start=1)})
        add_program(idf, f'CopySensors_{zone}', [f'set Copy{name}_{zone} = {prefix}_{name}_{zone}' for name in names])
        idf.newidfobject('EnergyManagementSystem:ProgramCallingManager', Name=f'CopySensors_{zone}',
                         EnergyPlus_Model_Calling_Point='BeginTimestepBeforePredictor',
                         Program_Name_1=f'CopySensors_{zone}')
        for copy in copies:
            idf.newidfobject('EnergyManagementSystem:OutputVariable', Name=copy, EMS_Variable_Name=copy,
                             Type_of_Data_in_Variable='Averaged', Update_Frequency='ZoneTimestep', Units='')
            idf.newidfobject('Output:Variable', Key_Value='*', Variable_Name=copy, Reporting_Frequency='Timestep')


def _remove_athb_hook(idf, zones):
    """Remove from a model of :func:`_athb_model` what stops the function of another hook, or would be twice in the
    model with it: the sensors of the hook of the ATHB (a model with them is refused: both hooks would set the same
    thermostats), and the variable and the outputs of the relative humidity that a hook reads (``HookRH_<zone>``),
    which the function of each hook adds."""
    from accim.sim.ems.hook_setpoints import HUMIDITY_PREFIX

    def is_humidity(name):
        return str(name).upper().startswith(HUMIDITY_PREFIX.upper())

    for prefix in ('ATHB_MAT', 'ATHB_MRT', 'ATHB_RH'):
        for zone in zones:
            idf.removeidfobject(idf.getobject('EnergyManagementSystem:Sensor', f'{prefix}_{zone}'))
    for declaration in idf.idfobjects['EnergyManagementSystem:GlobalVariable']:
        declaration.obj[1:] = [name for name in declaration.obj[1:] if not is_humidity(name)]
    for kind, field in (('EnergyManagementSystem:OutputVariable', 'Name'), ('Output:Variable', 'Variable_Name')):
        for output in [output for output in idf.idfobjects[kind] if is_humidity(output[field])]:
            idf.removeidfobject(output)


def _athb_model(folder, monkeypatch, end_day=21, copies=False, **arguments):
    """The output IDF of AddAccis of the sample model (INT EN16798, category II, comfort mode 3, full
    air-conditioning) for 15-21 July (or until ``end_day``), with the setpoints of the ATHB and the outputs of the zones
    at timestep frequency (and, with ``copies``, the copies of the values that the sensors of the hook read,
    :func:`_copy_sensors`); return its path and the hook."""
    from accim.sim.accis import AddAccis, load_idf

    folder.mkdir(parents=True)
    shutil.copy(SAMPLE_IDF, folder / 'TestModel.idf')
    model = load_idf(folder / 'TestModel.idf')
    run_period = model.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 7, 15
    run_period.End_Month, run_period.End_Day_of_Month = 7, end_day
    model.save()
    monkeypatch.chdir(folder)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        AddAccis(script_type='vrf_ac', supply_air_temp_input_method='temperature difference', output_type='standard',
                 output_frequencies=['timestep'], keep_existing_outputs=False, energyplus_version='auto',
                 setpoint_type='temperature', comfort_standard=[1], category=[2], comfort_mode=[3], confirm=True,
                 verbose=False)
    [path] = folder.glob('TestModel[[]*.idf')
    idf = load_idf(path)
    hook = ch.apply_athb_setpoints(idf, output_frequencies=['timestep'], **arguments)
    if copies:
        _copy_sensors(idf, 'ATHB')
    for variable in ('Zone Air Relative Humidity', 'Zone Mean Air Temperature', 'Zone Mean Radiant Temperature',
                     'Zone Thermal Comfort CEN 15251 Adaptive Model Running Average Outdoor Air Temperature'):
        idf.newidfobject('Output:Variable', Key_Value='*', Variable_Name=variable, Reporting_Frequency='Timestep')
    idf.saveas(str(folder / 'athb.idf'))
    path.unlink()
    (folder / 'TestModel.idf').unlink()
    return folder / 'athb.idf', hook


@needs_energyplus
def test_the_athb_setpoints_in_energyplus(tmp_path, monkeypatch):
    from accim.run import run_ep

    pythermalcomfort_models()
    model, hook = _athb_model(tmp_path / 'athb', monkeypatch, copies=True)
    shutil.copy(EPW, model.parent / 'Seville.epw')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        [result] = run_ep(only_accim_idfs=False, confirm=True, processes=1, backend='api', hooks=[hook])
    assert result.success, result.error
    results = pd.read_csv(model.parent / 'athb[Seville.csv')
    assert len(results) == 7 * 24 * STEPS
    columns = list(results.columns)

    def column(start):
        return results[next(c for c in columns if c.upper().startswith(start.upper()))]

    # The running mean that the sensor reads at the beginning of a timestep is that of the previous one (that of the
    # previous day at the first timestep of a day), and is 0 at the first timestep of the run period (as for the
    # ACCIS), which is not checked
    running_mean = column('PEOPLE BLOCK1:ZONE1:Zone Thermal Comfort CEN 15251 Adaptive Model Running Average').shift(1)
    for zone in ZONES:
        key = zone.replace('_', ':').upper()
        # The relative humidity that the sensor reads at the beginning of a timestep (copied by a program): that of the
        # last system timestep of the previous timestep. The output Zone Air Relative Humidity of EnergyPlus is a
        # variable of the system timestep, whose value in a row is the mean of the system timesteps of its timestep, so
        # it is not the value that the sensor reads in the next timestep when EnergyPlus shortened them (with the
        # outputs of each system timestep, on 2026-11-19: none in this week with the oversized VRF systems of the
        # sample model before its windows were closed on its design days; since then, 365 of its 1008 timesteps, most
        # of them while the windows of the model open and close at night and in the morning, with a relative humidity
        # up to 9.7 % apart from that of the previous row, and setpoints of the bisection up to 0.31 K apart)
        humidity = column(f'EMS:CopyRH_{zone} [')
        heating = column(f'AHST_SCH_{zone}:Schedule Value')
        cooling = column(f'ACST_SCH_{zone}:Schedule Value')
        expected = np.array([hook.operative_temperatures(humidity[t], running_mean[t]) for t in range(1, len(results))])
        # The setpoints without the tolerance are those of the bisection with the sensors of the zone (to its
        # tolerance), and the thermostats get them with the tolerance of the setpoints of the ACCIS (0.1 K)
        no_tolerance = np.column_stack([
            column(f'EMS:Adaptive Heating Setpoint Temperature_No Tolerance_{zone} [').iloc[1:].to_numpy(),
            column(f'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_{zone} [').iloc[1:].to_numpy()])
        assert np.abs(no_tolerance - expected).max() <= hook.tolerance_k
        np.testing.assert_allclose(heating.iloc[1:].to_numpy(), no_tolerance[:, 0] + 0.1, atol=1e-4)
        np.testing.assert_allclose(cooling.iloc[1:].to_numpy(), no_tolerance[:, 1] - 0.1, atol=1e-4)
        # The adapted clothing and metabolic rate of the running mean
        clo = column(f'EMS:ATHB_clo_{zone}').iloc[1:].to_numpy()
        met = column(f'EMS:ATHB_met_{zone}').iloc[1:].to_numpy()
        np.testing.assert_allclose(clo, [ch.athb_clo(1.1, value) for value in running_mean.iloc[1:]], atol=1e-5)
        np.testing.assert_allclose(met, [ch.athb_met(1.1, value) for value in running_mean.iloc[1:]], atol=1e-5)
        # The ATHB setpoints replace the adaptive setpoints of the ACCIS (category II of EN 16798-1) in its outputs
        adaptive = 0.33 * running_mean + 18.8 + 3
        reported = column(f'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_{zone} [')
        assert (np.abs(reported - adaptive).iloc[1:] > 0.1).mean() > 0.9
        pmv = column(f'EMS:ATHB_PMV_{zone}')
        assert pmv.iloc[1:].between(-3, 3).all()
        # The hour counters of the ACCIS follow the setpoints of the ATHB: occupied and comfortable if the operative
        # temperature of the previous timestep (that which the EMS reads) is within the setpoints without the
        # tolerance (the rows within 1e-3 K of a setpoint are not checked: the CSV has 6 significant digits)
        operative = column(f'{key}:Zone Operative Temperature').shift(1).iloc[1:].to_numpy()
        occupied = column(f'EMS:Occupied Hours_{zone} [').iloc[1:].to_numpy() > 0
        comfortable = column(f'EMS:Occupied Comfortable Hours_No Applicability_{zone} [').iloc[1:].to_numpy() > 0
        within = (operative <= no_tolerance[:, 1]) & (operative >= no_tolerance[:, 0])
        clear = np.minimum(np.abs(operative - no_tolerance[:, 0]), np.abs(operative - no_tolerance[:, 1])) > 1e-3
        assert occupied.any() and (comfortable[clear] == (within & occupied)[clear]).all()

        # The ATHB_PMV of the zone is that of the values that its sensors read (copied by a program): the mean air
        # temperature of the previous timestep (the output of the previous row, a variable of the zone timestep), the
        # mean radiant temperature that EnergyPlus has calculated for the timestep (that of the row itself) and the
        # relative humidity of the last system timestep of the previous timestep (see above); pythermalcomfort rounds
        # the ATHB_PMV to 3 decimals, which the 6 significant digits of the copies in the CSV file can move by one step
        air = column(f'{key}:Zone Mean Air Temperature').to_numpy()
        radiant = column(f'{key}:Zone Mean Radiant Temperature').to_numpy()
        copied = {name: column(f'EMS:Copy{name}_{zone} [').to_numpy() for name in ('MAT', 'MRT', 'RH')}
        np.testing.assert_allclose(copied['MAT'][1:], air[:-1], rtol=1e-6, atol=0)
        np.testing.assert_allclose(copied['MRT'][1:], radiant[1:], rtol=1e-6, atol=0)
        sensed = np.asarray(ch.athb_pmv(copied['MAT'][1:], copied['MRT'][1:], hook.air_speed, copied['RH'][1:],
                                        hook.met, running_mean.to_numpy()[1:]), dtype=float)
        np.testing.assert_allclose(pmv.to_numpy()[1:], sensed, rtol=0, atol=1e-3 + 1e-9)
        # With the outputs of the mean air and radiant temperatures and relative humidity of the previous row, it
        # differs by up to 0.03 in this week (task H4 of the review of 1.2.0, section 3.4; measured again on 2026-11-19
        # with the windows of the sample model closed on its design days: 0.029 and 0.026, median 0.004 and 0.005; up
        # to 0.02 before)
        humid = column(f'{key}:Zone Air Relative Humidity').to_numpy()
        previous = np.asarray(ch.athb_pmv(air[:-1], radiant[:-1], hook.air_speed, humid[:-1], hook.met,
                                          running_mean.to_numpy()[1:]), dtype=float)
        difference = np.abs(pmv.to_numpy()[1:] - previous)[1:]
        assert np.median(difference) <= 0.01 and difference.max() <= 0.03
        # The scientific claim, bounded: in the occupied timesteps with the cooling coil on in the previous timestep,
        # the ATHB_PMV is at most 0.25 above the cooling setpoint of the ATHB in at least 95 % of them (all, in this
        # week: at most 0.52 with the setpoint 0.5, in 251 and 224 timesteps, measured again on 2026-11-19 with the
        # windows of the sample model closed on its design days; at most 0.68, in 310, before)
        cooling_on = column(f'{key} VRF INDOOR UNIT DX COOLING COIL:Cooling Coil Total Cooling Rate').to_numpy() > 0
        occupied_hours = column(f'EMS:Occupied Hours_{zone} [').to_numpy() > 0
        selected = np.zeros(len(results), dtype=bool)
        selected[2:] = occupied_hours[1:-1] & cooling_on[1:-1]
        assert selected.sum() > 100
        assert np.mean(pmv.to_numpy()[selected] <= hook.athb_cooling_setpoint + 0.25) >= 0.95
        # No setpoint at the limits of temperature_range (10 to 30 °C): the cooling setpoints were 27.2 to 28.8 °C
        # (measured again on 2026-11-19 with the windows of the sample model closed on its design days; 27.4 to
        # 28.4 °C before)
        assert (column(f'EMS:ATHB_saturated_{zone}') == 0).all()


@needs_energyplus
def test_the_saturated_setpoints_of_the_athb_in_energyplus(tmp_path, monkeypatch):
    from accim.sim.energyplus_api import run_simulations

    pythermalcomfort_models()
    # Up to 27.5 °C, the cooling setpoints of the ATHB of these days (27.2 to 28.1 °C, measured again on 2026-11-19 with
    # the windows of the sample model closed on its design days; 27.4 to 28.4 °C in the week before) are often out of
    # the range
    model, hook = _athb_model(tmp_path / 'model', monkeypatch, end_day=16, temperature_range=(10.0, 27.5))
    [result] = run_simulations([(model, EPW, {'output_directory': tmp_path / 'api', 'output_prefix': 'run'})],
                               processes=1, before_programs=[hook])
    assert result.success, result.error
    results = pd.read_csv(tmp_path / 'api' / 'run.csv')
    for zone in ZONES:
        saturated = results[f'EMS:ATHB_saturated_{zone} [H](TimeStep)']
        cooling = results[f'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_{zone} [C](TimeStep)']
        heating = results[f'EMS:Adaptive Heating Setpoint Temperature_No Tolerance_{zone} [C](TimeStep)']
        at_limit = (cooling == 27.5) | (heating == 10.0)
        # The hours of the timesteps whose setpoints are at a limit (the first timestep, with trm = 0, too)
        assert 0 < at_limit.sum() < len(results)
        np.testing.assert_allclose(saturated.to_numpy(), np.where(at_limit, 1 / STEPS, 0.0), atol=1e-9)


@needs_energyplus
def test_the_athb_setpoints_with_the_people_objects_in_energyplus(tmp_path, monkeypatch):
    # Finding A4-2 of v04: the metabolic rate and the air speed of the People objects of the sample model (an activity
    # level of 110.7 W/person, 1.057 met, and 0.137 m/s, a relative air speed of 0.154 m/s), three days of July
    from accim.sim.accis import load_idf
    from accim.sim.energyplus_api import run_simulations

    pythermalcomfort_models()
    model, hook = _athb_model(tmp_path / 'model', monkeypatch, end_day=17, copies=True, met=None, air_speed=None)
    idf = load_idf(model)
    for name in {hook.people[zone][key] for zone in ZONES for key in ('activity', 'air_speed')}:
        idf.newidfobject('Output:Variable', Key_Value=name, Variable_Name='Schedule Value',
                         Reporting_Frequency='Timestep')
    idf.save()
    [result] = run_simulations([(model, EPW, {'output_directory': tmp_path / 'api', 'output_prefix': 'run'})],
                               processes=1, before_programs=[hook])
    assert result.success, result.error
    results = pd.read_csv(tmp_path / 'api' / 'run.csv')
    assert len(results) == 3 * 24 * STEPS
    columns = list(results.columns)

    def column(start):
        return results[next(c for c in columns if c.upper().startswith(start.upper()))]

    running_mean = column('PEOPLE BLOCK1:ZONE1:Zone Thermal Comfort CEN 15251 Adaptive Model Running Average').shift(1)
    for zone in ZONES:
        key = zone.replace('_', ':').upper()
        # The schedules of the timestep itself, which the sensors read (as those of the hooks of the SET)
        met = (column(f"{hook.people[zone]['activity']}:Schedule Value") / ch.MET_ACTIVITY_LEVEL).to_numpy()
        speed = column(f"{hook.people[zone]['air_speed']}:Schedule Value").to_numpy()
        relative = np.asarray(ch.relative_air_speed(speed, met), dtype=float)
        assert np.allclose(met, 110.7 / ch.MET_ACTIVITY_LEVEL) and np.allclose(relative, 0.154)
        # The adapted metabolic rate and clothing of the zone
        rows = range(1, len(results))
        np.testing.assert_allclose(column(f'EMS:ATHB_met_{zone}').iloc[1:],
                                   [ch.athb_met(met[t], running_mean[t]) for t in rows], atol=1e-5)
        np.testing.assert_allclose(column(f'EMS:ATHB_clo_{zone}').iloc[1:],
                                   [ch.athb_clo(met[t], running_mean[t]) for t in rows], atol=1e-5)
        # The setpoints without the tolerance are those of the bisection with those inputs, and the relative humidity
        # that the sensor reads (copied by a program: that of the last system timestep of the previous timestep, which
        # is not the output of the previous row after the timesteps whose system timesteps EnergyPlus shortened, see
        # test_the_athb_setpoints_in_energyplus)
        humidity = column(f'EMS:CopyRH_{zone} [')
        expected = np.array([hook.operative_temperatures(humidity[t], running_mean[t], met[t], relative[t])
                             for t in rows])
        no_tolerance = np.column_stack([
            column(f'EMS:Adaptive Heating Setpoint Temperature_No Tolerance_{zone} [').iloc[1:].to_numpy(),
            column(f'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_{zone} [').iloc[1:].to_numpy()])
        assert np.abs(no_tolerance - expected).max() <= hook.tolerance_k
        # And not those of the default inputs of the hook (1.1 met, 0.1 m/s)
        default = np.array([ch.AthbSetpointHook([zone]).operative_temperatures(humidity[t], running_mean[t])
                            for t in rows])
        assert np.abs(default - expected).mean() > 0.1


class _RunPeriodProbe:
    """A hook that records, at the beginning of each timestep, whether the hooks count its hours
    (``comfort_hooks._in_run_period``) and what the API of EnergyPlus says, and writes them in a JSON file at the end
    of the simulation (which runs in another process)."""

    runs_before_programs = True

    def __init__(self, path):
        self.path, self.records = str(path), []

    def __call__(self, controller, calling_point):
        if calling_point == CALLING_POINT:
            exchange = controller.api.exchange
            self.records.append([ch._in_run_period(controller), exchange.kind_of_sim(controller.state),
                                 bool(exchange.warmup_flag(controller.state))])

    def finish(self):
        import json

        Path(self.path).write_text(json.dumps(self.records), encoding='utf-8')


@needs_energyplus
def test_the_hooks_count_the_hours_of_the_run_period_only(tmp_path, monkeypatch):
    # Finding A7 of the self-audit of 2026-11-11, with the controller of the API: the timesteps of the run period of
    # the weather file out of its warm-up days, and not those of the design days of the sizing nor of the warm-up days
    import json

    from accim.sim.energyplus_api import run_simulations

    model, _ = _athb_model(tmp_path / 'model', monkeypatch, end_day=16)
    probe = _RunPeriodProbe(tmp_path / 'records.json')
    [result] = run_simulations([(model, EPW, {'output_directory': tmp_path / 'api', 'output_prefix': 'run'})],
                               processes=1, before_programs=[probe])
    assert result.success, result.error
    records = json.loads((tmp_path / 'records.json').read_text(encoding='utf-8'))
    counted = [record for record in records if record[0]]
    # Two days of six timesteps per hour
    assert len(counted) == 2 * 24 * STEPS
    assert all(kind == 3 and not warmup for _, kind, warmup in counted)
    # The design days of the sizing (out of their warm-up days too) and the warm-up days are left out
    assert any(kind != 3 and not warmup for _, kind, warmup in records)
    assert any(kind == 3 and warmup for _, kind, warmup in records)


@needs_energyplus
def test_without_the_hook_both_backends_give_the_same_results(tmp_path, monkeypatch):
    from accim.sim.energyplus_api import run_simulations

    model, _ = _athb_model(tmp_path / 'model', monkeypatch)
    energyplus = _energyplus_with_api() / 'energyplus.exe'
    ems = subprocess.run([str(energyplus), '-d', str(tmp_path / 'ems'), '-p', 'run', '-s', 'C', '-r', '-x', '-w',
                          str(EPW), str(model)], capture_output=True, text=True)
    assert ems.returncode == 0, ems.stdout[-3000:]
    [result] = run_simulations([(model, EPW, {'output_directory': tmp_path / 'api', 'output_prefix': 'run'})],
                               processes=1)
    assert result.success, result.error
    ems_results = pd.read_csv(tmp_path / 'ems' / 'run.csv')
    api_results = pd.read_csv(tmp_path / 'api' / 'run.csv')
    pd.testing.assert_frame_equal(api_results, ems_results, check_exact=True)
    # Without the hook, nothing sets the outputs of the ATHB
    assert (ems_results['EMS:ATHB_PMV_Block1_Zone1 [](TimeStep)'] == 0).all()


# The standard effective temperature (SET), proposal A6 -------------------------------------------------------------

def test_the_standard_effective_temperature_of_pythermalcomfort():
    set_tmp = pythermalcomfort_models().set_tmp
    for air, radiant, speed, humidity, met, clo in ((25, 25, 0.1, 50, 1.1, 0.5), (22, 24, 0.3, 40, 1.2, 1.0),
                                                     (28, 27, 0.8, 60, 1.0, 0.4)):
        expected = float(set_tmp(tdb=air, tr=radiant, v=speed, rh=humidity, met=met, clo=clo, limit_inputs=False,
                                 round_output=False).set)
        assert ch.standard_effective_temperature(air, radiant, speed, humidity, met, clo) == expected
        # Rounded to one decimal, it is that of pythermalcomfort with its limits of the inputs
        assert round(expected, 1) == pytest.approx(float(set_tmp(tdb=air, tr=radiant, v=speed, rh=humidity, met=met,
                                                                 clo=clo).set))
    sitting = ch.standard_effective_temperature(25, 25, 0.1, 50, 1.1, 0.5, position='sitting')
    assert sitting == float(set_tmp(tdb=25, tr=25, v=0.1, rh=50, met=1.1, clo=0.5, position='sitting',
                                    limit_inputs=False, round_output=False).set)


def test_the_bisection_of_the_set_brackets_its_setpoints():
    pythermalcomfort_models()
    hook = ch.SetSetpointHook(['Z'], set_cooling_setpoint=27.0, set_heating_setpoint=21.0, met=1.1, clo=0.5,
                              air_speed=0.1)
    for humidity in (30, 50, 70):
        heating, cooling = hook.operative_temperatures(humidity)
        assert 10 < heating < cooling < 40
        # The SET grows with the operative temperature, and the setpoint is the middle of an interval of 0.1 K or less
        # in which it crosses the setpoint of the SET
        for temperature, target in ((heating, 21.0), (cooling, 27.0)):
            below = hook.zone_set(temperature - 0.05, temperature - 0.05, humidity)
            above = hook.zone_set(temperature + 0.05, temperature + 0.05, humidity)
            assert below <= target <= above
    wide = ch.SetSetpointHook(['Z'], set_cooling_setpoint=60, set_heating_setpoint=-10, met=1.1, clo=0.5,
                              air_speed=0.1)
    assert wide.operative_temperatures(50) == (10.0, 40.0)


def test_the_set_hook_sets_the_setpoints_of_its_table():
    pythermalcomfort_models()
    hook = ch.SetSetpointHook(ZONES, set_cooling_setpoint=26.5, set_heating_setpoint=20.5, met=1.2, clo=0.7,
                              air_speed=0.2, position='sitting')
    # The table: the setpoints of each relative humidity from 0 to 100 %, and their linear interpolation
    assert len(hook.table) == 101
    assert hook.setpoints_of_humidity(40) == hook.operative_temperatures(40)
    middle = hook.setpoints_of_humidity(40.5)
    assert middle == pytest.approx(tuple((a + b) / 2 for a, b in zip(hook.table[40], hook.table[41])))
    assert all(abs(a - b) <= hook.tolerance_k for a, b in zip(middle, hook.operative_temperatures(40.5)))
    assert hook.setpoints_of_humidity(120) == hook.setpoints_of_humidity(100)
    controller = _Controller({'SET_RH_Block1_Zone1': 55.0, 'SET_RH_Block1_Zone2': 35.5})
    hook(controller, 'ENDOFZONETIMESTEPBEFOREZONEREPORTING')
    assert _given(controller, 'Block1_Zone1') is None
    # Nothing is set out of its calling point: not the outputs of the setpoints of the SET either
    assert controller.values == {'SET_RH_BLOCK1_ZONE1': 55.0, 'SET_RH_BLOCK1_ZONE2': 35.5}
    hook(controller, CALLING_POINT)
    for zone, humidity in {'Block1_Zone1': 55.0, 'Block1_Zone2': 35.5}.items():
        heating, cooling = hook.setpoints_of_humidity(humidity)
        assert _given(controller, zone) == (heating, cooling)
        assert hook.setpoints[zone] == (heating, cooling)
        # The setpoints of the SET of the hook, the numbers with which it was made (the outputs SET Heating
        # Setpoint_<zone> and SET Cooling Setpoint_<zone>, since 2026-12-23)
        assert (controller.get(f'SET_H_SP_{zone}'), controller.get(f'SET_C_SP_{zone}')) == (20.5, 26.5)
        # Without the temperatures of the zone, no SET of the zone, and none of its inputs
        assert controller.get(f'SET_{zone}') is None
        assert _set_inputs(controller, zone) == [None] * 7
    # With the mean air and radiant temperatures of a zone, its SET, also with the table (since 2026-12-23): with the
    # mean radiant temperature of the zone, though the setpoints are those of a mean radiant temperature equal to
    # the air temperature
    controller = _Controller({'SET_RH_Block1_Zone1': 55.0, 'SET_MAT_Block1_Zone1': 25.5, 'SET_MRT_Block1_Zone1': 26.5,
                              'SET_RH_Block1_Zone2': 35.5, 'SET_MAT_Block1_Zone2': 22.0})
    hook(controller, CALLING_POINT)
    assert controller.get('SET_Block1_Zone1') == ch.standard_effective_temperature(25.5, 26.5, 0.2, 55.0, 1.2, 0.7,
                                                                                    'sitting')
    assert controller.get('SET_Block1_Zone1') == hook.zone_set(25.5, 26.5, 55.0)
    assert controller.get('SET_Block1_Zone2') is None
    assert _given(controller, 'Block1_Zone2') == hook.setpoints_of_humidity(35.5)
    # And the inputs of that SET as the hook used them (since 2026-12-23): the temperatures that its sensors read, the
    # numbers of the occupants of the hook and their posture (1, sitting), with the relative humidity that it read.
    # The SET of those outputs, in the order of the arguments of the function, is that of the zone
    inputs = _set_inputs(controller, 'Block1_Zone1')
    assert list(ch.SET_INPUT_OUTPUTS.values()) == [
        ('SETin_MAT', 'C'), ('SETin_MRT', 'C'), ('SETin_Vel', 'm/s'), ('SETin_RH', '%'), ('SETin_Met', 'met'),
        ('SETin_Clo', 'clo'), ('SETin_Posture', '')]
    assert ch.set_input_outputs('Z') == [f'SET Input {name}_Z' for name in (
        'Air Temperature', 'Mean Radiant Temperature', 'Air Speed', 'Relative Humidity', 'Metabolic Rate',
        'Clothing Insulation', 'Posture')] == [f'{output}_Z' for output in ch.SET_INPUT_OUTPUTS]
    assert inputs == [25.5, 26.5, 0.2, 55.0, 1.2, 0.7, 1]
    assert ch.standard_effective_temperature(*inputs[:-1], {1: 'sitting', 2: 'standing'}[inputs[-1]]) == (
        controller.get('SET_Block1_Zone1'))
    # The zone without its SET has none of them: the relative humidity that the hook read in the timestep is another
    # output, that of every hook (HookRH_<zone>)
    assert _set_inputs(controller, 'Block1_Zone2') == [None] * 7 and controller.get('HookRH_Block1_Zone2') == 35.5
    # Standing above 1.2 met, without a posture given: 2
    standing = ch.SetSetpointHook(['Block1_Zone1'], set_cooling_setpoint=26.5, set_heating_setpoint=20.5, met=1.5,
                                  clo=0.7, air_speed=0.2)
    standing(controller, CALLING_POINT)
    assert standing.position == 'standing' and controller.get('SETin_Posture_Block1_Zone1') == 2
    assert controller.get('SET_Block1_Zone1') == ch.standard_effective_temperature(25.5, 26.5, 0.2, 55.0, 1.5, 0.7,
                                                                                    'standing')
    # In a timestep in which the hook calculates no SET of a zone (here, without its air temperature; in a
    # simulation, with an activity level of 0), the SET that the model reports keeps its value, and so do its seven
    # inputs, the relative humidity among them, though the hook has read another one (HookRH_<zone>, which is that of
    # each timestep): the SET of the reported inputs is still the reported SET (the review of 2026-12-23, which found
    # that it was not while the relative humidity of the inputs was HookRH_<zone>)
    hook(controller, CALLING_POINT)
    before = (controller.get('SET_Block1_Zone1'), _set_inputs(controller, 'Block1_Zone1'))
    assert before[1] == [25.5, 26.5, 0.2, 55.0, 1.2, 0.7, 1]
    controller.set('SET_MAT_Block1_Zone1', None)
    controller.set('SET_RH_Block1_Zone1', 70.0)
    hook(controller, CALLING_POINT)
    assert (controller.get('SET_Block1_Zone1'), _set_inputs(controller, 'Block1_Zone1')) == before
    assert controller.get('HookRH_Block1_Zone1') == 70.0
    assert _given(controller, 'Block1_Zone1') == hook.setpoints_of_humidity(70.0)
    # In a timestep in which the hook gives no setpoints of the operative temperature (without the relative humidity
    # of a zone), the setpoints of the SET are still its numbers: they are averaged outputs
    warmup = _Controller({})
    hook(warmup, CALLING_POINT)
    for zone in ZONES:
        assert _given(warmup, zone) is None and warmup.get(f'HookSetpoints_{zone}') == -1
        assert (warmup.get(f'SET_H_SP_{zone}'), warmup.get(f'SET_C_SP_{zone}')) == (20.5, 26.5)
        assert warmup.get(f'SET_{zone}') is None
        # The inputs of the SET keep their values in the timesteps without it (none here), as the SET does; the
        # relative humidity that the hook read is 0 (none)
        assert _set_inputs(warmup, zone) == [None] * 7 and warmup.get(f'HookRH_{zone}') == 0.0
    # The prefixes of those variables are those of the outputs of the models (apply_set_setpoints)
    assert hook._setpoint_variables == ('SET_H_SP', 'SET_C_SP') == tuple(ch.SET_SETPOINT_OUTPUTS.values())
    assert list(ch.SET_SETPOINT_OUTPUTS) == ['SET Heating Setpoint', 'SET Cooling Setpoint']
    assert hook.runs_before_programs
    with pytest.raises(RuntimeError, match='must run before the EMS programs'):
        hook(_Controller({'SET_RH_Block1_Zone1': 55.0}, after_programs=[hook]), CALLING_POINT)
    copy = pickle.loads(pickle.dumps(hook))
    assert copy.position == 'sitting' and copy.table == hook.table


def test_the_arguments_of_the_set_hook_are_checked():
    values = dict(zones=['Z'], set_cooling_setpoint=27, set_heating_setpoint=21, met=1.1, clo=0.5, air_speed=0.1)
    for arguments, message in ((dict(set_heating_setpoint=27), 'must be lower than set_cooling_setpoint'),
                               (dict(met=-1), 'met must be between 0.0'),
                               (dict(clo='0.5'), 'clo must be a number'),
                               (dict(position='lying'), "position must be 'standing', 'sitting' or None"),
                               (dict(tolerance_k=-1), 'tolerance_k must be between 0.0'),
                               (dict(method='newton'), "method must be one of \\['table', 'bisection'\\]")):
        with pytest.raises(ValueError, match=message):
            ch.SetSetpointHook(**{**values, **arguments})
    # Out of the limits of the inputs of pythermalcomfort, it warns
    for arguments in (dict(met=0.8), dict(clo=2.0), dict(air_speed=2.5)):
        # By bisection, the hook calculates nothing when it is made (pythermalcomfort.models is not needed)
        with pytest.warns(UserWarning, match='out of the range of the SET of pythermalcomfort'):
            ch.SetSetpointHook(**{**values, **arguments, 'method': 'bisection'})
    # The metabolic rate, clothing insulation and air speed of the People objects (None) and the mean radiant
    # temperature of the zones need the bisection (task F1): the table depends on the relative humidity only
    for arguments in (dict(met=None), dict(clo=None), dict(air_speed=None), dict(tr_mode='zone')):
        with pytest.raises(ValueError, match="method='table' needs met, clo and air_speed"):
            ch.SetSetpointHook(**{**values, **arguments})
    with pytest.raises(ValueError, match="method='table' needs met, clo and air_speed"):
        ch.SetSetpointHook(['Z'], set_cooling_setpoint=27, set_heating_setpoint=21)
    with pytest.raises(ValueError, match="tr_mode must be one of \\['equal_air', 'zone'\\]"):
        ch.SetSetpointHook(**{**values, 'method': 'bisection', 'tr_mode': 'surfaces'})


def test_the_posture_of_the_set_hook_by_default():
    pythermalcomfort_models()
    values = dict(zones=['Z'], set_cooling_setpoint=27, set_heating_setpoint=21, clo=0.5, air_speed=0.1,
                  method='bisection')
    # Sitting for sedentary occupants (1.2 met or less), standing above it
    assert [ch.SetSetpointHook(met=met, **values).position for met in (1.0, 1.2, 1.3)] == ['sitting', 'sitting',
                                                                                         'standing']
    assert ch.SetSetpointHook(met=1.1, position='standing', **values).position == 'standing'


def test_the_set_hook_by_bisection(monkeypatch):
    pythermalcomfort_models()
    hook = ch.SetSetpointHook(ZONES, set_cooling_setpoint=27.0, set_heating_setpoint=21.0, met=1.1, clo=0.5,
                              air_speed=0.1, method='bisection')
    # No table: the setpoints of each humidity are those of the bisection
    assert hook.table is None and hook.position == 'sitting'
    assert hook.setpoints_of_humidity(47.3) == hook.operative_temperatures(47.3)
    controller = _Controller({'SET_RH_Block1_Zone1': 55.0, 'SET_MAT_Block1_Zone1': 25.5, 'SET_MRT_Block1_Zone1': 26.5,
                              'SET_RH_Block1_Zone2': 35.5})
    hook(controller, CALLING_POINT)
    assert _given(controller, 'Block1_Zone1') == hook.operative_temperatures(55.0)
    assert _given(controller, 'Block1_Zone2') == hook.operative_temperatures(35.5)
    # The SET of each zone, from its mean air and radiant temperatures and humidity (not without them)
    assert controller.get('SET_Block1_Zone1') == ch.standard_effective_temperature(25.5, 26.5, 0.1, 55.0, 1.1, 0.5,
                                                                                    'sitting')
    assert controller.get('SET_Block1_Zone2') is None
    # The setpoints of the SET of the hook, in both zones
    for zone in ZONES:
        assert (controller.get(f'SET_H_SP_{zone}'), controller.get(f'SET_C_SP_{zone}')) == (21.0, 27.0)
    # The inputs of the SET of the zone, as with the table
    assert _set_inputs(controller, 'Block1_Zone1') == [25.5, 26.5, 0.1, 55.0, 1.1, 0.5, 1]
    # prepare() calls the SET with numbers and with arrays of two values, as the bisection does (also with the mean
    # radiant temperature of the zone, a number, task F1); with the table, with numbers only: the SET of each zone,
    # which the hook calculates in the callbacks with either method (since 2026-12-23; nothing, before)
    table = ch.SetSetpointHook(['Z'], set_cooling_setpoint=27.0, set_heating_setpoint=21.0, met=1.1, clo=0.5,
                               air_speed=0.1)
    calls = []
    monkeypatch.setattr(ch, 'standard_effective_temperature', lambda *args: calls.append(np.shape(args[0])))
    hook.prepare()
    assert calls == [(), (2,), (2,)]
    calls.clear()
    table.saturated_hours = {'Z': 1.0}
    table.prepare()
    assert calls == [()] and table.saturated_hours == {}
    copy = pickle.loads(pickle.dumps(hook))
    assert copy.method == 'bisection' and copy.table is None


def test_run_simulation_prepares_the_hooks():
    from accim.sim.energyplus_api import prepare_hooks

    prepared = []

    class Prepared:
        def prepare(self):
            prepared.append(self)

        def __call__(self, controller, calling_point):
            return None

    hooks = [Prepared(), lambda controller, calling_point: None, Prepared()]
    prepare_hooks(hooks)
    assert prepared == [hooks[0], hooks[2]]


def test_run_simulation_prepares_the_hooks_before_it_loads_the_api(monkeypatch):
    # Finding A6 of the self-audit of 2026-11-11: run_simulation calls prepare() of the hooks (before and after the
    # programs) in the process of the simulation before it loads the library of the API of EnergyPlus, which the hook of
    # the SET with method='bisection' needs (the first call of set_tmp after loading the library stopped the process)
    from accim.sim.energyplus_api import runner

    calls = []

    class Stop(Exception):
        pass

    class Prepared:
        def __init__(self, name):
            self.name = name

        def prepare(self):
            calls.append(f'prepare {self.name}')

        def __call__(self, controller, calling_point):
            return None

    def load_energyplus_api(version):
        calls.append('load')
        raise Stop

    monkeypatch.setattr(runner, 'load_energyplus_api', load_energyplus_api)
    with pytest.raises(Stop):
        runner.run_simulation(SAMPLE_IDF, before_programs=[Prepared('before')], after_programs=[Prepared('after')])
    assert calls == ['prepare before', 'prepare after', 'load']


def test_the_set_of_the_results_of_a_simulation(tmp_path):
    pythermalcomfort_models()
    hook = ch.SetSetpointHook(ZONES, set_cooling_setpoint=27.0, set_heating_setpoint=21.0, met=1.2, clo=0.6,
                              air_speed=0.2, method='bisection')
    hook.keys = {'Block1_Zone1': 'Block1:Zone1', 'Block1_Zone2': 'Block1:Zone2'}
    results = pd.DataFrame({
        'Date/Time': [' 07/15  01:00:00', ' 07/15  02:00:00', ' 07/15  03:00:00'],
        'BLOCK1:ZONE1:Zone Mean Air Temperature [C](Hourly)': [24.0, 25.0, np.nan],
        'BLOCK1:ZONE1:Zone Mean Radiant Temperature [C](Hourly)': [25.0, 26.5, 26.0],
        'BLOCK1:ZONE1:Zone Air Relative Humidity [%](Hourly)': [50.0, 60.0, 55.0],
        'BLOCK1:ZONE2:Zone Mean Air Temperature [C](Hourly)': [22.0, 23.0, 24.0],
        'BLOCK1:ZONE2:Zone Mean Radiant Temperature [C](Hourly)': [21.0, 22.5, 23.0],
        'BLOCK1:ZONE2:Zone Air Relative Humidity [%](Hourly)': [40.0, 45.0, 50.0],
    })
    found = ch.set_of_results(results, hook)
    assert list(found.columns) == ['SET_Block1_Zone1', 'SET_Block1_Zone2']
    for zone, number in (('Block1_Zone1', 1), ('Block1_Zone2', 2)):
        key = f'BLOCK1:ZONE{number}'
        for row in range(3):
            air = results[f'{key}:Zone Mean Air Temperature [C](Hourly)'][row]
            if np.isnan(air):
                assert np.isnan(found[f'SET_{zone}'][row])
                continue
            expected = ch.standard_effective_temperature(
                air, results[f'{key}:Zone Mean Radiant Temperature [C](Hourly)'][row], 0.2,
                results[f'{key}:Zone Air Relative Humidity [%](Hourly)'][row], 1.2, 0.6, 'sitting')
            assert found[f'SET_{zone}'][row] == pytest.approx(expected, abs=1e-9)
    # From the CSV file, and with the keys of the zones by default
    results.to_csv(tmp_path / 'results.csv', index=False)
    hook.keys = {}
    pd.testing.assert_frame_equal(ch.set_of_results(tmp_path / 'results.csv', hook), found)
    with pytest.raises(ValueError, match=r"Zone Mean Radiant Temperature.*Block1_Zone2"):
        ch.set_of_results(results.drop(columns='BLOCK1:ZONE2:Zone Mean Radiant Temperature [C](Hourly)'), hook)


@needs_idd
def test_apply_set_setpoints_prepares_the_model(tmp_path):
    # The hook of the table calculates its setpoints when it is made
    pythermalcomfort_models()
    idf = _model(tmp_path)
    counts = {kind: len(idf.idfobjects[kind]) for kind in ('EnergyManagementSystem:GlobalVariable',
                                                          'EnergyManagementSystem:OutputVariable')}
    hook = ch.apply_set_setpoints(idf, set_cooling_setpoint=27, set_heating_setpoint=21, met=1.1, clo=0.5,
                                  air_speed=0.1)
    assert isinstance(hook, ch.SetSetpointHook) and sorted(hook.zones) == ZONES and hook.method == 'table'
    assert hook.keys == {'Block1_Zone1': 'Block1:Zone1', 'Block1_Zone2': 'Block1:Zone2'}
    # The sensors and the variables of the setpoints of the hook (one global variable object for each zone,
    # accim.sim.ems.hook_setpoints), and, in another one for each zone, with their outputs: the SET of the zone and
    # the setpoints of the SET (with the table too, since 2026-12-23; no output of the SET with it, before), the hours
    # of its setpoints at the limits of their range (task A6), the seven inputs of the SET as the hook uses them
    # (since 2026-12-23) and the relative humidity that the hook reads in every timestep (HookRH_<zone>, for check 4
    # of verify_accim_simulation); and that of the program that tells that the hook is missing (WarnMissingHook)
    counts['EnergyManagementSystem:GlobalVariable'] += 2 * len(ZONES) + 1
    counts['EnergyManagementSystem:OutputVariable'] += 12 * len(ZONES)
    assert {kind: len(idf.idfobjects[kind]) for kind in counts} == counts
    sensors = {s.Name: s for s in idf.idfobjects['EnergyManagementSystem:Sensor']}
    ems_outputs = {o.Name: o for o in idf.idfobjects['EnergyManagementSystem:OutputVariable']}
    declared = [[str(name) for name in g.fieldvalues[1:]] for g in idf.idfobjects['EnergyManagementSystem:GlobalVariable']]
    # The outputs of EnergyPlus of the SET of each zone, at the frequency of the outputs of the ACCIS of the model
    requested = {(o.Key_Value, o.Variable_Name, o.Reporting_Frequency) for o in idf.idfobjects['Output:Variable']}
    for zone in ZONES:
        key = hook.keys[zone]
        for prefix, variable in (('SET_MAT', 'Zone Mean Air Temperature'), ('SET_MRT', 'Zone Mean Radiant Temperature'),
                                 ('SET_RH', 'Zone Air Relative Humidity')):
            sensor = sensors[f'{prefix}_{zone}']
            assert (sensor.OutputVariable_or_OutputMeter_Index_Key_Name,
                    sensor.OutputVariable_or_OutputMeter_Name) == (key, variable)
            assert (key, variable, 'Hourly') in requested
        # The outputs of the zone, in their order: its SET, the setpoints of the SET and the seven inputs of its SET
        # as the hook uses them (whose EMS global variables have other names, without spaces), its hours with a
        # setpoint at a limit, and the relative humidity that the hook reads in every timestep
        assert ch.set_zone_outputs(zone) == [f'SET_{zone}', f'SET Heating Setpoint_{zone}',
                                             f'SET Cooling Setpoint_{zone}', f'SETsaturated_{zone}']
        names = (ch.set_zone_outputs(zone)[:3] + ch.set_input_outputs(zone)
                 + [f'SETsaturated_{zone}', f'HookRH_{zone}'])
        assert [name for name in ems_outputs if name in names] == names
        variables = ([f'SET_{zone}', f'SET_H_SP_{zone}', f'SET_C_SP_{zone}']
                     + [f'{prefix}_{zone}' for prefix, _ in ch.SET_INPUT_OUTPUTS.values()]
                     + [f'SETsaturated_{zone}', f'HookRH_{zone}'])
        assert variables in declared
        for name, variable, kind, units in zip(names, variables, ('Averaged',) * 10 + ('Summed', 'Averaged'),
                                               ('C', 'C', 'C', 'C', 'C', 'm/s', '%', 'met', 'clo', '', 'H', '%')):
            output = ems_outputs[name]
            assert (output.EMS_Variable_Name, output.Type_of_Data_in_Variable, output.Units,
                    output.Update_Frequency) == (variable, kind, units, 'ZoneTimestep')
            assert ('*', name, 'Hourly') in requested
    assert ch.set_zone_outputs('Z') == ['SET_Z', 'SET Heating Setpoint_Z', 'SET Cooling Setpoint_Z', 'SETsaturated_Z']
    # The ATHB and the SET would set the same thermostats
    with pytest.raises(ValueError, match='already has the setpoints of the ATHB or of the SET'):
        ch.apply_athb_setpoints(idf)
    with pytest.raises(ValueError, match='already has the setpoints of the ATHB or of the SET'):
        ch.apply_set_setpoints(idf, set_cooling_setpoint=27, set_heating_setpoint=21, met=1.1, clo=0.5, air_speed=0.1)
    # With the bisection, the output of the SET of each zone, at the frequencies given
    (tmp_path / 'bisection').mkdir()
    other = _model(tmp_path / 'bisection')
    hook = ch.apply_set_setpoints(other, set_cooling_setpoint=27, set_heating_setpoint=21, met=1.1, clo=0.5,
                                  air_speed=0.1, method='bisection', output_frequencies=['timestep'])
    assert hook.method == 'bisection'
    declared = {str(name) for g in other.idfobjects['EnergyManagementSystem:GlobalVariable'] for name in g.fieldvalues[1:]}
    ems_outputs = {o.Name: o for o in other.idfobjects['EnergyManagementSystem:OutputVariable']}
    requested = {(o.Key_Value, o.Variable_Name, o.Reporting_Frequency) for o in other.idfobjects['Output:Variable']}
    for zone in ZONES:
        output = ems_outputs[f'SET_{zone}']
        assert f'SET_{zone}' in declared
        assert (output.EMS_Variable_Name, output.Type_of_Data_in_Variable, output.Units) == (f'SET_{zone}', 'Averaged',
                                                                                              'C')
        assert ('*', f'SET_{zone}', 'Timestep') in requested
        saturated = ems_outputs[f'SETsaturated_{zone}']
        assert (saturated.Type_of_Data_in_Variable, saturated.Units) == ('Summed', 'H')
        assert f'SETsaturated_{zone}' in declared and ('*', f'SETsaturated_{zone}', 'Timestep') in requested
        assert (hook.keys[zone], 'Zone Mean Radiant Temperature', 'Timestep') in requested
        # The setpoints of the SET, as with the table
        for name, variable in ((f'SET Heating Setpoint_{zone}', f'SET_H_SP_{zone}'),
                               (f'SET Cooling Setpoint_{zone}', f'SET_C_SP_{zone}')):
            assert variable in declared and ems_outputs[name].EMS_Variable_Name == variable
            assert ('*', name, 'Timestep') in requested
        # And the inputs of the SET as the hook uses them
        for name, (prefix, units) in zip(ch.set_input_outputs(zone), ch.SET_INPUT_OUTPUTS.values()):
            variable = f'{prefix}_{zone}'
            assert variable in declared and (ems_outputs[name].EMS_Variable_Name, ems_outputs[name].Units) == (
                variable, units)
            assert ('*', name, 'Timestep') in requested


@needs_energyplus
def test_the_set_setpoints_in_energyplus(tmp_path, monkeypatch):
    from accim.run import run_ep
    from accim.sim.accis import load_idf

    pythermalcomfort_models()
    model, athb = _athb_model(tmp_path / 'set', monkeypatch)
    # The same model with the setpoints of the SET instead of those of the ATHB
    idf = load_idf(model)
    _remove_athb_hook(idf, athb.zones)
    hook = ch.apply_set_setpoints(idf, set_cooling_setpoint=27, set_heating_setpoint=21, met=1.1, clo=0.5,
                                  air_speed=0.1)
    # The values that the sensors of the hook read, copied by a program
    _copy_sensors(idf, 'SET')
    idf.save()
    shutil.copy(EPW, model.parent / 'Seville.epw')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        [result] = run_ep(only_accim_idfs=False, confirm=True, processes=1, backend='api', hooks=[hook])
    assert result.success, result.error
    results = pd.read_csv(model.parent / 'athb[Seville.csv')
    columns = list(results.columns)

    def column(start):
        return results[next(c for c in columns if c.upper().startswith(start.upper()))]

    for zone in ZONES:
        humidity = column(f'EMS:CopyRH_{zone} [')
        interpolated = np.array([hook.setpoints_of_humidity(humidity[t]) for t in range(1, len(results))])
        exact = np.array([hook.operative_temperatures(humidity[t]) for t in range(1, len(results), 50)])
        heating = column(f'EMS:Adaptive Heating Setpoint Temperature_No Tolerance_{zone} [').iloc[1:].to_numpy()
        cooling = column(f'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_{zone} [').iloc[1:].to_numpy()
        # The setpoints of the table of the hook, interpolated with the relative humidity that the sensor reads (that of
        # the last system timestep of the previous timestep, which is not the output of the previous row after the
        # timesteps whose system timesteps EnergyPlus shortened, see test_the_athb_setpoints_in_energyplus), within the
        # tolerance of the bisection of the exact setpoints
        assert np.abs(heating - interpolated[:, 0]).max() <= 1e-3
        assert np.abs(cooling - interpolated[:, 1]).max() <= 1e-3
        assert np.abs(heating[::50] - exact[:, 0]).max() <= hook.tolerance_k + 1e-3
        assert np.abs(cooling[::50] - exact[:, 1]).max() <= hook.tolerance_k + 1e-3
        # The thermostats get them with the tolerance of the setpoints of the ACCIS (0.1 K)
        np.testing.assert_allclose(column(f'AHST_SCH_{zone}:Schedule Value').iloc[1:].to_numpy(), heating + 0.1,
                                   atol=1e-4)
        np.testing.assert_allclose(column(f'ACST_SCH_{zone}:Schedule Value').iloc[1:].to_numpy(), cooling - 0.1,
                                   atol=1e-4)
        # The SET of the zone, also with the table (since 2026-12-23): that of the mean air and radiant temperatures
        # and of the humidity that its sensors read, with the inputs of the occupants of the hook (the SET of numbers
        # that the hook calculates in the callbacks: run_simulation prepares it for that, as with the bisection)
        air, radiant = (column(f'EMS:Copy{name}_{zone} [').iloc[1:].to_numpy() for name in ('MAT', 'MRT'))
        reported = column(f'EMS:SET_{zone} [').iloc[1:].to_numpy()
        np.testing.assert_allclose(reported, hook.zone_set(air, radiant, humidity.iloc[1:].to_numpy()), atol=1e-6)
        assert 15 < reported.min() < reported.max() < 35
        # And the setpoints of the SET, the two numbers of the hook, in every timestep of the run period (the first
        # one too, in which the hook gives no setpoints of the operative temperature)
        for name, value in (('SET Heating Setpoint', 21.0), ('SET Cooling Setpoint', 27.0)):
            assert set(column(f'EMS:{name}_{zone} [C]')) == {value}
        # The inputs of that SET as the hook used them (since 2026-12-23): the temperatures and the humidity that
        # its sensors read, the numbers of the occupants of the hook and their posture (1, sitting, with 1.1 met); the
        # SET of those outputs alone is SET_<zone>, in every timestep of the run period
        inputs = [column(f'EMS:{name} [').to_numpy() for name in ch.set_input_outputs(zone)]
        for found, copy in zip((inputs[0], inputs[1], inputs[3]), ('MAT', 'MRT', 'RH')):
            np.testing.assert_allclose(found[1:], column(f'EMS:Copy{copy}_{zone} [').iloc[1:].to_numpy(), rtol=0,
                                       atol=1e-9)
        assert [set(values) for values in (inputs[2], inputs[4], inputs[5], inputs[6])] == [{0.1}, {1.1}, {0.5}, {1.0}]
        again = [ch.standard_effective_temperature(*(float(values[t]) for values in inputs[:-1]), 'sitting')
                 for t in range(len(results))]
        np.testing.assert_allclose(column(f'EMS:SET_{zone} [').to_numpy(), again, rtol=0, atol=1e-9)


@needs_energyplus
def test_the_set_setpoints_by_bisection_in_energyplus(tmp_path, monkeypatch):
    from accim.run import run_ep
    from accim.sim.accis import load_idf

    pythermalcomfort_models()
    model, athb = _athb_model(tmp_path / 'set', monkeypatch, end_day=16)
    idf = load_idf(model)
    _remove_athb_hook(idf, athb.zones)
    hook = ch.apply_set_setpoints(idf, set_cooling_setpoint=27, set_heating_setpoint=21, met=1.1, clo=0.5,
                                  air_speed=0.1, method='bisection')
    # The values that the sensors of the hook read (those of the end of the previous timestep, while the outputs of
    # EnergyPlus of a timestep are its means), copied by a program into reported variables
    from accim.sim.ems.programs import add_program

    for zone in ZONES:
        names = [f'Copy{prefix}_{zone}' for prefix in ('MAT', 'MRT', 'RH')]
        idf.newidfobject('EnergyManagementSystem:GlobalVariable',
                         **{f'Erl_Variable_{n}_Name': name for n, name in enumerate(names, start=1)})
        add_program(idf, f'CopySensors_{zone}', [f'set Copy{prefix}_{zone} = SET_{prefix}_{zone}'
                                                 for prefix in ('MAT', 'MRT', 'RH')])
        idf.newidfobject('EnergyManagementSystem:ProgramCallingManager', Name=f'CopySensors_{zone}',
                         EnergyPlus_Model_Calling_Point='BeginTimestepBeforePredictor',
                         Program_Name_1=f'CopySensors_{zone}')
        for name in names:
            idf.newidfobject('EnergyManagementSystem:OutputVariable', Name=name, EMS_Variable_Name=name,
                             Type_of_Data_in_Variable='Averaged', Update_Frequency='ZoneTimestep', Units='')
            idf.newidfobject('Output:Variable', Key_Value='*', Variable_Name=name, Reporting_Frequency='Timestep')
    idf.save()
    shutil.copy(EPW, model.parent / 'Seville.epw')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        [result] = run_ep(only_accim_idfs=False, confirm=True, processes=1, backend='api', hooks=[hook])
    # set_tmp runs in the callbacks: run_simulation calls hook.prepare() in the process of the simulation before it loads
    # the library of the API of EnergyPlus (until 2026-12-31, its first call after it stopped the process with an access
    # violation if Python was not 3.12, see load_energyplus_api)
    assert result.success, result.error
    results = pd.read_csv(model.parent / 'athb[Seville.csv')
    assert len(results) == 2 * 24 * STEPS
    columns = list(results.columns)

    def column(start):
        return results[next(c for c in columns if c.upper().startswith(start.upper()))]

    found = ch.set_of_results(results, hook)
    for zone in ZONES:
        air, radiant, humidity = (column(f'EMS:Copy{prefix}_{zone} [').iloc[1:].to_numpy()
                                  for prefix in ('MAT', 'MRT', 'RH'))
        # The setpoints without the tolerance are those of the bisection with the humidity that the sensor reads
        rows = list(range(0, len(air), 25))
        expected = np.array([hook.operative_temperatures(humidity[t]) for t in rows])
        heating = column(f'EMS:Adaptive Heating Setpoint Temperature_No Tolerance_{zone} [').iloc[1:].to_numpy()[rows]
        cooling = column(f'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_{zone} [').iloc[1:].to_numpy()[rows]
        np.testing.assert_allclose(heating, expected[:, 0], atol=1e-6)
        np.testing.assert_allclose(cooling, expected[:, 1], atol=1e-6)
        # The SET of the zone, from the mean air and radiant temperatures and the humidity that its sensors read
        reported = column(f'EMS:SET_{zone} [').iloc[1:].to_numpy()
        np.testing.assert_allclose(reported, hook.zone_set(air, radiant, humidity), atol=1e-6)
        # set_of_results gives the SET of the outputs of each row (their means in the timestep): close to that of the
        # next row, whose sensors read the values of the end of the timestep
        difference = np.abs(found[f'SET_{zone}'].shift(1).iloc[1:].to_numpy() - reported)
        assert np.median(difference) < 0.05, np.median(difference)
        # The setpoints of the SET of the hook, in every timestep (since 2026-12-23)
        for name, value in (('SET Heating Setpoint', 21.0), ('SET Cooling Setpoint', 27.0)):
            assert set(column(f'EMS:{name}_{zone} [C]')) == {value}
        # And the SET of the inputs that the hook reports, alone, is SET_<zone> in every timestep
        inputs = [column(f'EMS:{name} [').to_numpy() for name in ch.set_input_outputs(zone)]
        again = [ch.standard_effective_temperature(*(float(values[t]) for values in inputs[:-1]), 'sitting')
                 for t in range(len(results))]
        np.testing.assert_allclose(column(f'EMS:SET_{zone} [').to_numpy(), again, rtol=0, atol=1e-9)


class _ConstantHook:
    """A hook of the setpoints (as those of accim.sim.comfort_hooks) that gives constant setpoints to the zones."""

    runs_before_programs = True

    def __init__(self, zones, heating, cooling):
        self.zones, self.heating, self.cooling = list(zones), heating, cooling

    def __call__(self, controller, calling_point):
        if calling_point == CALLING_POINT:
            for zone in self.zones:
                ch._give_setpoints(controller, zone, self.heating, self.cooling)


@needs_energyplus
def test_the_setpoints_of_a_hook_are_the_same_with_both_backends(tmp_path, monkeypatch):
    from accim.sim.accis import load_idf
    from accim.sim.ems.programs import set_program_lines
    from accim.sim.energyplus_api import run_simulations

    model, _ = _athb_model(tmp_path / 'model', monkeypatch)
    # The EMS backend cannot run the hook: the programs of the model give the same setpoints (21.5 and 26.5 °C) at the
    # beginning of RunACCIS_<zone>, as the hook does before the programs with the backend of the API
    emulated = load_idf(model)
    for zone in ZONES:
        program = emulated.getobject('EnergyManagementSystem:Program', f'RunACCIS_{zone}')
        lines = [str(value).strip() for value in program.fieldvalues[2:]]
        set_program_lines(program, [f'set HookAHST_{zone} = 21.5', f'set HookACST_{zone} = 26.5',
                                    f'set HookSetpoints_{zone} = 1'] + lines)
    emulated.saveas(str(tmp_path / 'emulated.idf'))
    energyplus = _energyplus_with_api() / 'energyplus.exe'
    ems = subprocess.run([str(energyplus), '-d', str(tmp_path / 'ems'), '-p', 'run', '-s', 'C', '-r', '-x', '-w',
                          str(EPW), str(tmp_path / 'emulated.idf')], capture_output=True, text=True)
    assert ems.returncode == 0, ems.stdout[-3000:]
    [result] = run_simulations([(model, EPW, {'output_directory': tmp_path / 'api', 'output_prefix': 'run'})],
                               processes=1, before_programs=[_ConstantHook(ZONES, 21.5, 26.5)])
    assert result.success, result.error
    ems_results = pd.read_csv(tmp_path / 'ems' / 'run.csv')
    api_results = pd.read_csv(tmp_path / 'api' / 'run.csv')
    pd.testing.assert_frame_equal(api_results, ems_results, check_exact=True)
    # The applied setpoints, the setpoints without the tolerance and the hour counters follow those of the hook
    for zone in ZONES:
        assert (ems_results[f'ACST_SCH_{zone.upper()}:Schedule Value [](TimeStep)'].iloc[1:] == 26.4).all()
        assert (ems_results[f'AHST_SCH_{zone.upper()}:Schedule Value [](TimeStep)'].iloc[1:] == 21.6).all()
        no_tolerance = ems_results[f'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_{zone} [C](TimeStep)']
        assert (no_tolerance.iloc[1:] == 26.5).all()
        key = zone.replace('_', ':').upper()
        operative = ems_results[f'{key}:Zone Operative Temperature [C](TimeStep)'].shift(1).iloc[1:]
        occupied = ems_results[f'EMS:Occupied Hours_{zone} [H](TimeStep)'].iloc[1:] > 0
        comfortable = ems_results[f'EMS:Occupied Comfortable Hours_No Applicability_{zone} [H](TimeStep)'].iloc[1:] > 0
        within = (operative <= 26.5) & (operative >= 21.5)
        clear = (np.minimum(np.abs(operative - 21.5), np.abs(operative - 26.5)) > 1e-3).to_numpy()
        assert (comfortable[clear] == (within & occupied)[clear]).all()


# Mixed mode with EnergyPlus (decision of the author of 2026-11-24; its programs with the Erl interpreter are above) ---

#: The offset of the ventilation setpoint of the models in mixed mode of the tests with EnergyPlus (K): not 0, so that
#: the tests tell the ventilation setpoint with the offset from that without it
VST_OFFSET = -0.5
#: The limits of the ventilation of those models, those of AddAccis by default: the windows open with the outdoor
#: temperature above the heating setpoint minus the first one (K), and with the wind speed up to the second one (m/s)
MIN_OUTDOOR_TEMP_OFFSET, MAX_WIND_SPEED = 50, 50
#: The sensors of the ACCIS that the program ApplyAST_<zone> of mixed mode reads with the VRF systems of accim
#: (accim.sim.ems.program_lines.APPLY_AST_MIXED_MODE), by the names of their copies in those models
_MIXED_MODE_SENSORS = {'OpT': '{zone}_OpT', 'OutT': '{zone}_OutT', 'Wind': '{zone}_WindSpeed',
                       'Cool': '{zone}_CoolCoil', 'Heat': '{zone}_HeatCoil', 'Occ': 'Occ_count_{zone}'}


def _mixed_mode_model(folder, monkeypatch, setpoints, ventilation_control, begin, end):
    """The output IDF of AddAccis of the sample model in mixed mode (the VRF systems of accim, 'vrf_mm', HVAC mode 2,
    INT EN16798, category II, comfort mode 3, an offset of the ventilation setpoint of :data:`VST_OFFSET` and the
    limits of the outdoor temperature and the wind speed of AddAccis by default) from ``begin`` to ``end`` ((month,
    day)), with the setpoints of a hook ('sun2026', 'pmv' or 'athb', with its defaults) and the outputs at timestep
    frequency: also, for each zone, the flag ``HookVST_<zone>`` of the EMS (1 in the timesteps in which the hook gave
    its setpoints, accim.sim.ems.hook_setpoints) and the copies ``Copy<name>_<zone>`` of the values that the sensors
    of the ACCIS (:data:`_MIXED_MODE_SENSORS`) and those of the hook read at the beginning of each timestep (as
    :func:`_copy_sensors`); return its path and the hook."""
    from accim.sim.accis import AddAccis, load_idf
    from accim.sim.ems.programs import add_program

    folder.mkdir(parents=True)
    shutil.copy(SAMPLE_IDF, folder / 'TestModel.idf')
    model = load_idf(folder / 'TestModel.idf')
    run_period = model.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = begin
    run_period.End_Month, run_period.End_Day_of_Month = end
    model.save()
    monkeypatch.chdir(folder)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        AddAccis(script_type='vrf_mm', supply_air_temp_input_method='temperature difference', output_type='standard',
                 output_frequencies=['timestep'], keep_existing_outputs=False, energyplus_version='auto',
                 setpoint_type='temperature', comfort_standard=[1], category=[2], comfort_mode=[3], hvac_mode=[2],
                 ventilation_control=[ventilation_control], ventilation_setpoint_offset=[VST_OFFSET],
                 min_outdoor_temp_offset=[MIN_OUTDOOR_TEMP_OFFSET], max_wind_speed=[MAX_WIND_SPEED], confirm=True,
                 verbose=False)
    [path] = folder.glob('TestModel[[]*.idf')
    idf = load_idf(path)
    if setpoints == 'athb':
        hook = ch.apply_athb_setpoints(idf, output_frequencies=['timestep'])
        hook_sensors = {'RH': 'ATHB_RH_{zone}', 'RMOT': 'RMOT'}
    else:
        apply = {'sun2026': ch.apply_sun2026_setpoints, 'pmv': ch.apply_pmv_hook_setpoints}[setpoints]
        hook = apply(idf, output_frequencies=['timestep'])
        hook_sensors = {name: f'SET_{name}_{{zone}}' for name in ('RH', 'MRT', 'Act', 'Clo', 'Vel')}
    for zone in ZONES:
        copies = {f'Copy{name}_{zone}': sensor.format(zone=zone)
                  for name, sensor in {**_MIXED_MODE_SENSORS, **hook_sensors}.items()}
        idf.newidfobject('EnergyManagementSystem:GlobalVariable',
                         **{f'Erl_Variable_{n}_Name': copy for n, copy in enumerate(copies, start=1)})
        add_program(idf, f'CopySensors_{zone}', [f'set {copy} = {sensor}' for copy, sensor in copies.items()])
        idf.newidfobject('EnergyManagementSystem:ProgramCallingManager', Name=f'CopySensors_{zone}',
                         EnergyPlus_Model_Calling_Point='BeginTimestepBeforePredictor',
                         Program_Name_1=f'CopySensors_{zone}')
        for name in (*copies, f'HookVST_{zone}'):
            idf.newidfobject('EnergyManagementSystem:OutputVariable', Name=name, EMS_Variable_Name=name,
                             Type_of_Data_in_Variable='Averaged', Update_Frequency='ZoneTimestep', Units='')
            idf.newidfobject('Output:Variable', Key_Value='*', Variable_Name=name, Reporting_Frequency='Timestep')
    idf.saveas(str(folder / 'mixed.idf'))
    path.unlink()
    (folder / 'TestModel.idf').unlink()
    return folder / 'mixed.idf', hook


def _hook_setpoints(hook, copied, row):
    """The setpoints (heating, cooling) of a hook of :func:`_mixed_mode_model` in a timestep, without the tolerance:
    those of its bisection with the values that its sensors read (their copies)."""
    if isinstance(hook, ch.AthbSetpointHook):
        return hook.operative_temperatures(copied['RH'][row], copied['RMOT'][row])
    return hook.operative_temperatures(copied['RH'][row], copied['MRT'][row],
                                       copied['Act'][row] / ch.MET_ACTIVITY_LEVEL, copied['Clo'][row],
                                       copied['Vel'][row])


@needs_energyplus
@pytest.mark.parametrize('ventilation_control', [2, 1])
@pytest.mark.parametrize('setpoints, begin, end', [('sun2026', (7, 2), (7, 3)), ('pmv', (7, 4), (7, 5)),
                                                    ('athb', (7, 2), (7, 3))])
def test_the_windows_of_mixed_mode_follow_the_setpoints_of_the_hook_in_energyplus(tmp_path, monkeypatch, setpoints,
                                                                                    begin, end, ventilation_control):
    # Two days of July in Seville of the sample model in mixed mode with the setpoints of each hook and the ventilation
    # controls 2 and 1: the programs of mixed mode (SetVST, ApplyHookVST_<zone> and ApplyAST_<zone>) decide with the
    # setpoints of the hook, timestep by timestep, with the values that their sensors read. The days of each hook are
    # two in which its zones both ventilate and are cooled while they are occupied: 2 and 3 July (up to 34 and 29 °C
    # outdoors) with the causal SET model and the ATHB, and 4 and 5 July, cooler (up to 24.6 and 26 °C), with the PMV,
    # whose cooling setpoint is about 27 °C: on 2 and 3 July, its VRF systems cool in all the occupied timesteps but
    # the first one of each day, and its windows never open (measured on 2026-11-24)
    from accim.sim.energyplus_api import run_simulations

    pythermalcomfort_models()
    model, hook = _mixed_mode_model(tmp_path / 'model', monkeypatch, setpoints, ventilation_control, begin, end)
    [result] = run_simulations([(model, EPW, {'output_directory': tmp_path / 'api', 'output_prefix': 'run'})],
                               processes=1, before_programs=[hook])
    assert result.success, result.error
    results = pd.read_csv(tmp_path / 'api' / 'run.csv')
    assert len(results) == 2 * 24 * STEPS
    columns = list(results.columns)

    def column(start):
        return results[next(c for c in columns if c.upper().startswith(start.upper()))].to_numpy(dtype=float)

    for zone in ZONES:
        key = zone.replace('_', ':').upper()
        copied = {name: column(f'EMS:Copy{name}_{zone} [')
                  for name in (*_MIXED_MODE_SENSORS, *(('RH', 'RMOT') if setpoints == 'athb'
                                                       else ('RH', 'MRT', 'Act', 'Clo', 'Vel')))}
        # The setpoints of the zone that the programs of mixed mode read (roundedAHST and roundedACST: those of the
        # thermostats, with the tolerance of the setpoints of the ACCIS, 0.1 K) and those without the tolerance
        heating = column(f'EMS:Adaptive Heating Setpoint Temperature_{zone} [')
        cooling = column(f'EMS:Adaptive Cooling Setpoint Temperature_{zone} [')
        heating_no_tolerance = column(f'EMS:Adaptive Heating Setpoint Temperature_No Tolerance_{zone} [')
        cooling_no_tolerance = column(f'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_{zone} [')
        ventilation_setpoint = column(f'EMS:Ventilation Setpoint Temperature_{zone} [')
        minimum_outdoor = column(f'EMS:Minimum Outdoor Temperature for ventilation_{zone} [')
        # (a) The hook gave its setpoints to the zone in every timestep (the flag of ApplyHookSetpoints_<zone>): those
        # without the tolerance are those of its bisection with the values that its sensors read (every 25 timesteps),
        # and those of the thermostats are 0.1 K within them (and rounded)
        assert (column(f'EMS:HookVST_{zone} [') == 1).all()
        rows = list(range(0, len(results), 25))
        expected = np.array([_hook_setpoints(hook, copied, row) for row in rows])
        np.testing.assert_allclose(heating_no_tolerance[rows], expected[:, 0], rtol=0, atol=1e-6)
        np.testing.assert_allclose(cooling_no_tolerance[rows], expected[:, 1], rtol=0, atol=1e-6)
        np.testing.assert_allclose(heating - heating_no_tolerance, 0.1, rtol=0, atol=1.1e-4)
        np.testing.assert_allclose(cooling_no_tolerance - cooling, 0.1, rtol=0, atol=1.1e-4)
        # So the ventilation setpoint is, with the ventilation control 2, the midpoint of the two setpoints of the zone
        # plus the offset (ApplyHookVST_<zone>), and not the comfort temperature of the comfort standard of the zone
        # plus the offset (SetVST, without the hook: 0.39 K away from it or more in every timestep, measured on
        # 2026-11-24); and, with the ventilation control 1, the heating setpoint plus the offset (SetVST). The minimum
        # outdoor temperature is the heating setpoint minus its offset
        if ventilation_control == 2:
            np.testing.assert_allclose(ventilation_setpoint, (cooling + heating) / 2 + VST_OFFSET, rtol=0, atol=1e-9)
            comfort = column(f'EMS:Comfort Temperature_{zone} [')
            assert np.abs(ventilation_setpoint - (comfort + VST_OFFSET)).min() > 0.25
        else:
            np.testing.assert_allclose(ventilation_setpoint, heating + VST_OFFSET, rtol=0, atol=1e-9)
        np.testing.assert_allclose(minimum_outdoor, heating - MIN_OUTDOOR_TEMP_OFFSET, rtol=0, atol=1e-9)
        # (b) The zone ventilates in a timestep (ApplyAST_<zone> counts its ventilation hours, and
        # SetWindowOperation_<window> opens its windows) if it is occupied, its coils were off, and its operative
        # temperature is above the ventilation setpoint, below the cooling setpoint and above the outdoor temperature,
        # with the outdoor temperature above the minimum and the wind speed up to the maximum; and only then
        hours = column(f'EMS:Ventilation Hours_{zone} [')
        ventilated = hours > 0
        occupied = copied['Occ'] > 0
        hvac_off = (copied['Cool'] == 0) & (copied['Heat'] == 0)
        decided = (occupied & hvac_off & (copied['OpT'] > ventilation_setpoint) & (copied['OpT'] < cooling)
                   & (copied['OutT'] < copied['OpT']) & (copied['OutT'] > minimum_outdoor)
                   & (copied['Wind'] <= MAX_WIND_SPEED))
        assert (ventilated == decided).all()
        # So it does not ventilate in the timesteps whose operative temperature is not below the cooling setpoint of
        # the thermostat (that of the hook minus the tolerance, so those above the cooling setpoint of the hook are
        # among them), nor in those whose coils were on; the zone has occupied timesteps of both kinds (18 to 99 and 50
        # to 110 of its 144, measured on 2026-11-24)
        warm = copied['OpT'] >= cooling
        conditioned = ~hvac_off
        assert (occupied & warm).any() and not ventilated[warm].any()
        assert (occupied & conditioned).any() and not ventilated[conditioned].any()
        # (c) And it ventilates in some timesteps (21 to 92 of its 144 occupied ones), in which, and only in which,
        # EnergyPlus opens its windows: the air change rate through the openings of its AirflowNetwork is above 1 ach in
        # them (13.6 ach or more), and below it in the others (0.28 ach at most: the cracks)
        assert ventilated.any()
        np.testing.assert_allclose(hours[ventilated], 1 / STEPS, rtol=0, atol=1e-9)
        air_changes = column(f'{key}:AFN Zone Ventilation Air Change Rate [')
        assert air_changes[ventilated].min() > 1 > air_changes[~ventilated].max()
        # The thermostats get the setpoints of the hook, with the tolerance, in the occupied timesteps without
        # ventilation (ApplyAST_<zone> does not set them while the zone ventilates)
        closed = occupied & ~ventilated
        np.testing.assert_allclose(column(f'AHST_SCH_{zone}:Schedule Value')[closed], heating[closed], rtol=0,
                                   atol=1e-4)
        np.testing.assert_allclose(column(f'ACST_SCH_{zone}:Schedule Value')[closed], cooling[closed], rtol=0,
                                   atol=1e-4)
