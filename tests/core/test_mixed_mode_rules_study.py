"""Tests of the script that compares rules of mixed mode (``tools/mixed_mode_rules.py``, a study for the author to
choose a rule from; it changes nothing in accim): the present rule of the ACCIS as the script writes it again is that
of the ACCIS (in the Erl interpreter of accim and in EnergyPlus), and what each candidate changes."""
import importlib.util
import itertools
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from accim.sim.ems import program_lines as pl

from .test_comfort_hooks import EPW, ZONES, _model, needs_energyplus, needs_idd

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / 'tools' / 'mixed_mode_rules.py'
#: The setpoints of the zone of the programs: the windows are open between VST and ACST
VST, ACST, AHST = 25.0, 28.0, 21.0
OUTPUTS = ('ACST_Act_Z', 'AHST_Act_Z', 'VentHours_Z', 'Z_Win_VentOpenFact')


def _script():
    spec = importlib.util.spec_from_file_location('mixed_mode_rules', SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _erl(programs):
    from accim.sim.ems.erl import ErlProgramSet, variables_in_programs

    erl = ErlProgramSet(programs, global_variables=set().union(*variables_in_programs(programs).values()))
    erl.strict = True
    return erl


def _timestep(erl, programs, operative, outdoor, cooling=0.0, heating=0.0, occupants=2.0, wind=3.0, control=2.0,
              design_day=0.0, volume=300.0):
    """Run the programs of a zone 'Z' and of its window 'Z_Win' for a timestep; the thermostat had 55 and -55 °C."""
    values = dict(Z_OpT=operative, Z_OutT=outdoor, Z_WindSpeed=wind, Z_CoolCoil=cooling, Z_HeatCoil=heating,
                  Occ_count_Z=occupants, Z_Win_OpT=operative, Z_Win_OutT=outdoor, Z_Win_WindSpeed=wind,
                  Z_Win_CoolCoil=cooling, Z_Win_HeatCoil=heating, Z_Win_Occ_count=occupants, Z_Win_MyVOF=0.4,
                  roundedACST=ACST, roundedAHST=AHST, ACSTnoTol=ACST + 0.1, VST=VST, MinOutTemp=10.0, MaxWindSpeed=10.0,
                  VentCtrl=control, HVACmode=2.0, DesignDay=design_day, ZoneTimeStep=1 / 6, ZoneAirVolume_Z=volume,
                  ACST_Act_Z=55.0, AHST_Act_Z=-55.0, VentHours_Z=9.0, Z_Win_VentOpenFact=9.0)
    for name, value in values.items():
        erl.set(name, value)
    for program in programs:
        erl.run(program)
    return tuple(erl.get(name) for name in OUTPUTS)


def _rule(rules, **rule):
    """The interpreter of the programs of a rule of the script, with its variables at 0 (as InitMixedModeRule)."""
    erl = _erl({'Zone': rules.zone_lines('Z', **dict(rules.DEFAULTS, **rule)),
                'Window': rules.window_lines('Z_Win', 'Z')})
    for name in ('MMvent_Z', 'MMopen_Z', 'MMlock_Z', 'MMtrial_Z'):
        erl.set(name, 0.0)
    return erl


def test_the_rules_of_the_study():
    rules = _script()

    # The model as accim writes it, the present rule written again, and the candidates: each one changes something
    assert rules.RULES['stock'] is None and rules.RULES['present'] == {}
    package = {name: rule['package'] for name, rule in rules.RULES.items() if rule and 'package' in rule}
    assert all(rule and set(rule) <= set(rules.DEFAULTS) for name, rule in rules.RULES.items()
               if name not in ('stock', 'present', *package))
    assert rules.DEFAULTS['thermostat'] == 'keep' and rules.DEFAULTS['changeover'] is None
    # With a changeover the cooling stops while the windows are open (with the heating or without it); the air
    # changes are those of a changeover
    assert all(rule['thermostat'] in ('off', 'no_cooling') for rule in rules.RULES.values()
               if rule and 'changeover' in rule)
    # The changeover that accim has since 2026-12-23, and its option with neither heating nor cooling while the windows
    # are open, of the next day, by their arguments of modify_accis: the rules of the script that they must give the
    # results of
    from accim.sim.ems.changeover import ARGUMENTS
    from accim.sim.ems.hvac_off import ARGUMENT

    assert sorted(package) == ['accim_chg2', 'accim_chg2_ach10', 'accim_chg2_lock18', 'accim_off', 'accim_off_chg2']
    changeover = {name: arguments for name, arguments in package.items() if name != 'accim_off'}
    assert all(set(arguments) <= {*ARGUMENTS, ARGUMENT} and arguments['changeover_temp_diff'] == 2.0
               for arguments in changeover.values())
    assert {name for name, arguments in package.items() if ARGUMENT in arguments} == {'accim_off', 'accim_off_chg2'}
    assert package['accim_off'] == {ARGUMENT: True} and package['accim_off_chg2'][ARGUMENT] is True
    for wrong in (dict(thermostat='on'), dict(changeover=2.0), dict(changeover=2.0, thermostat='refresh'),
                  dict(thermostat='off', ach=10.0), dict(thermostat='off', changeover=0.0, ach=10.0)):
        with pytest.raises(ValueError):
            rules.zone_lines('Z', **wrong)
    # EnergyPlus allows five levels of nested IF blocks
    for name, rule in rules.RULES.items():
        if name in package:
            continue
        depth = most = 0
        for line in rules.zone_lines('Z', **dict(rules.DEFAULTS, **(rule or {}))):
            word = line.split()[0].lower()
            depth += (word == 'if') - (word == 'endif')
            most = max(most, depth)
        assert depth == 0 and most <= 5


def test_the_present_rule_written_again_is_that_of_the_accis():
    rules = _script()
    stock = _erl({'Zone': pl.format_lines(pl.APPLY_AST_MIXED_MODE, zone='Z'),
                  'Window': pl.format_lines(pl.SET_WINDOW_OPERATION, window='Z_Win')})
    again = _rule(rules)
    cases = itertools.product(
        (22.0, 24.9, 25.0, 25.1, 27.0, 27.9, 28.0, 28.1),   # the operative temperature, around VST and ACST
        (5.0, 20.0, 24.9, 27.5, 30.0),                      # the outdoor air: below its minimum, cooler, warmer
        ((0.0, 0.0), (500.0, 0.0), (0.0, 500.0)),           # the coils of the previous timestep
        (0.0, 2.0), (3.0, 12.0), (0.0, 1.0, 2.0, 3.0), (0.0, 1.0))
    found = set()
    for operative, outdoor, (cooling, heating), occupants, wind, control, design_day in cases:
        arguments = dict(cooling=cooling, heating=heating, occupants=occupants, wind=wind, control=control,
                         design_day=design_day)
        expected = _timestep(stock, ('Zone', 'Window'), operative, outdoor, **arguments)
        assert _timestep(again, ('Zone', 'Window'), operative, outdoor, **arguments) == expected, (operative, arguments)
        found.add(expected)
    # The cases have the windows open with both opening factors (and the thermostat as it was), the zone without
    # occupants, and the thermostat with the setpoints
    assert {(55.0, -55.0, 1 / 6, 1.0), (55.0, -55.0, 1 / 6, 0.4), (100.0, -100.0, 0.0, 0.0),
            (ACST, AHST, 0.0, 0.0)} <= found


def test_the_thermostat_of_a_zone_with_its_windows_open():
    rules = _script()
    programs = ('Zone', 'Window')

    # The present rule leaves the thermostat as it was; the candidates give it the setpoints of the rule, or stop it
    assert _timestep(_rule(rules), programs, 26.0, 20.0) == (55.0, -55.0, 1 / 6, 0.4)
    assert _timestep(_rule(rules, thermostat='refresh'), programs, 26.0, 20.0) == (ACST, AHST, 1 / 6, 0.4)
    assert _timestep(_rule(rules, thermostat='off'), programs, 26.0, 20.0) == (100.0, -100.0, 1 / 6, 0.4)
    # ... or stop its cooling only, with the heating setpoint that it had (the changeover of accim)
    assert _timestep(_rule(rules, thermostat='no_cooling'), programs, 26.0, 20.0) == (100.0, -55.0, 1 / 6, 0.4)
    # With the windows closed (the coil cooled, or the zone is at its cooling setpoint), the setpoints of the rule
    for rule in ({}, {'thermostat': 'refresh'}, {'thermostat': 'off'}, {'thermostat': 'no_cooling'}):
        assert _timestep(_rule(rules, **rule), programs, 26.0, 20.0, cooling=500.0) == (ACST, AHST, 0.0, 0.0)
        assert _timestep(_rule(rules, **rule), programs, 28.0, 20.0) == (ACST, AHST, 0.0, 0.0)


def test_the_hysteresis_of_the_ventilation_setpoint():
    rules = _script()
    erl = _rule(rules, thermostat='off', hysteresis=1.0)
    opened, closed = (100.0, -100.0, 1 / 6, 0.4), (ACST, AHST, 0.0, 0.0)

    # The windows open above the ventilation setpoint, stay open down to 1 K below it, and open again above it
    steps = [(25.5, opened), (24.5, opened), (24.1, opened), (24.0, closed), (24.5, closed), (25.0, closed),
             (25.1, opened), (24.2, opened)]
    assert [_timestep(erl, ('Zone', 'Window'), operative, 18.0) for operative, _ in steps] == [e for _, e in steps]
    # Without it, they close at the ventilation setpoint
    erl = _rule(rules, thermostat='off')
    assert [_timestep(erl, ('Zone', 'Window'), operative, 18.0) for operative in (25.5, 24.5)] == [opened, closed]


def test_the_changeover_from_the_cooling_to_the_windows():
    rules = _script()
    programs = ('Zone', 'Window')
    opened, cooled = (100.0, -100.0, 1 / 6, 0.4), (ACST, AHST, 0.0, 0.0)

    # The present rule (and the candidates without a changeover): no windows while the coil has load
    assert _timestep(_rule(rules, thermostat='off'), programs, 28.0, 20.0, cooling=800.0) == cooled
    # The changeover: the coil cooled and the outdoor air is 2 K cooler or more: the windows open and the coil stops
    erl = _rule(rules, thermostat='off', changeover=2.0)
    assert _timestep(erl, programs, 28.0, 26.1, cooling=800.0) == cooled        # 1.9 K cooler
    assert _timestep(erl, programs, 28.6, 20.0, cooling=800.0) == cooled        # too far above the cooling setpoint
    assert _timestep(erl, programs, 28.2, 20.0, heating=800.0) == cooled        # the coil heated
    assert _timestep(erl, programs, 28.2, 26.0, cooling=800.0) == opened
    assert (erl.get('MMtrial_Z'), erl.get('MMlock_Z')) == (2, 0)
    # For two timesteps, the zone may be up to 0.5 K above the cooling setpoint; then, below it
    assert _timestep(erl, programs, 28.4, 26.0) == opened
    assert _timestep(erl, programs, 28.3, 26.0) == opened
    assert _timestep(erl, programs, 27.9, 26.0) == opened
    # The windows cannot keep it below the cooling setpoint: they close, and the coil cools for six timesteps before
    # another changeover
    assert _timestep(erl, programs, 28.1, 26.0) == cooled and erl.get('MMlock_Z') == 6
    for left in (5, 4, 3, 2, 1):
        assert _timestep(erl, programs, 28.0, 20.0, cooling=800.0) == cooled and erl.get('MMlock_Z') == left
    assert _timestep(erl, programs, 28.0, 20.0, cooling=800.0) == opened and erl.get('MMlock_Z') == 0
    # The windows that fail within the two timesteps (more than 0.5 K above the cooling setpoint) close too
    assert _timestep(erl, programs, 28.6, 20.0) == cooled and erl.get('MMlock_Z') == 6
    # Windows that close because the zone is cool, or the outdoor air warm, leave no lock
    erl = _rule(rules, thermostat='off', changeover=2.0)
    assert _timestep(erl, programs, 27.0, 20.0) == opened
    assert _timestep(erl, programs, 24.9, 20.0) == cooled and erl.get('MMlock_Z') == 0
    # Without occupants, no changeover; on a design day, neither
    erl = _rule(rules, thermostat='off', changeover=2.0)
    assert _timestep(erl, programs, 28.2, 20.0, cooling=800.0, occupants=0.0) == (100.0, -100.0, 0.0, 0.0)
    assert _timestep(erl, programs, 28.2, 20.0, cooling=800.0, design_day=1.0) == cooled


def test_the_changeover_of_the_loads_that_the_windows_can_take():
    rules = _script()
    erl = _rule(rules, thermostat='off', changeover=2.0, ach=10.0)
    opened, cooled = (100.0, -100.0, 1 / 6, 0.4), (ACST, AHST, 0.0, 0.0)

    # 3 kW with the outdoor air 3 K cooler, in 300 m3: 3000 x 3600 / (1206 x 3 x 300) = 9.95 air changes per hour
    assert rules.AIR_HEAT_CAPACITY == 1206.0
    assert _timestep(erl, ('Zone', 'Window'), 28.0, 25.0, cooling=3100.0) == cooled
    assert _timestep(erl, ('Zone', 'Window'), 28.0, 25.0, cooling=3000.0) == opened


@needs_idd
def test_the_script_writes_a_rule_in_a_model(tmp_path):
    rules = _script()
    model = _model(tmp_path, script_type='vrf_mm')

    zones = rules.mixed_mode_zones(model)
    assert sorted(zones) == sorted(ZONES) and all(len(windows) >= 1 for windows in zones.values())
    assert rules.hvac_modes(model) == {2}
    found = rules.apply_rule(model, thermostat='off', changeover=2.0)
    assert found == zones
    programs = {str(program.Name): [str(line).strip() for line in program.fieldvalues[2:]]
                for program in model.idfobjects['EnergyManagementSystem:Program']}
    for zone, windows in zones.items():
        assert programs[f'ApplyAST_{zone}'] == rules.zone_lines(zone, **dict(rules.DEFAULTS, thermostat='off',
                                                                              changeover=2.0))
        for window in windows:
            assert programs[f'SetWindowOperation_{window}'] == rules.window_lines(window, zone)
    # Its variables start at 0 in each environment, and the windows of each zone are an output
    assert sorted(programs['InitMixedModeRule']) == sorted(
        f'set {name}_{zone} = 0' for zone in ZONES for name in ('MMvent', 'MMopen', 'MMlock', 'MMtrial'))
    declared = {str(value) for variable in model.idfobjects['EnergyManagementSystem:GlobalVariable']
                for value in variable.fieldvalues[1:]}
    assert {f'MMlock_{zone}' for zone in ZONES} <= declared
    assert {f'MM Windows Open_{zone}' for zone in ZONES} <= {
        str(output.Name) for output in model.idfobjects['EnergyManagementSystem:OutputVariable']}
    # The rules are those of HVAC mode 2
    from accim.sim.accis import modify_accis

    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        modify_accis(model, hvac_mode=0)
    assert rules.hvac_modes(model) == {0}
    with pytest.raises(ValueError, match='HVAC mode 2'):
        rules.apply_rule(model)


@needs_energyplus
def test_the_present_rule_written_again_in_energyplus(tmp_path):
    # Measured on 2026-12-23 (EnergyPlus 25.1; the sample model in Seville, 4 to 6 November, EN 16798-1, HVAC mode 2
    # and ventilation control 0; in a year, the windows of this model open in 20 days, these among them): the model
    # with the present rule as the script writes it gives the results of the model as accim writes it, in every column
    # and row. In these days, most of the timesteps with the windows open have a coil with load too (the thermostat
    # keeps its setpoints while they are open); with the thermostat off while the windows are open, none
    from accim.sim.accis import load_idf
    from accim.sim.energyplus_api import run_simulations

    rules = _script()
    model = _model(tmp_path, script_type='vrf_mm')
    run_period = model.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 11, 4
    run_period.End_Month, run_period.End_Day_of_Month = 11, 6
    rules.add_timestep_outputs(model)
    zones = rules.mixed_mode_zones(model)
    model.saveas(str(tmp_path / 'base.idf'))
    # Each model is read from the same file and written again, as the script does: a model that is written, read and
    # written again gives results that differ in their last digits (1e-8 K in these days)
    for name, rule in (('stock', None), ('present', {}), ('off', {'thermostat': 'off'})):
        model = load_idf(tmp_path / 'base.idf')
        if rule is not None:
            rules.apply_rule(model, **rule)
        model.saveas(str(tmp_path / f'{name}.idf'))
    jobs = [(tmp_path / f'{name}.idf', EPW, {'output_directory': tmp_path / f'{name}_run', 'output_prefix': 'run'})
            for name in ('stock', 'present', 'off')]
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        results = run_simulations(jobs, processes=3)
    assert all(result.success for result in results), [result.error for result in results]
    stock, present = (pd.read_csv(tmp_path / f'{name}_run' / 'run.csv') for name in ('stock', 'present'))
    common = [column for column in stock.columns if column != 'Date/Time']
    assert len(common) > 100 and set(common) <= set(present.columns)
    for column in common:
        assert np.array_equal(stock[column].to_numpy(dtype=float), present[column].to_numpy(dtype=float),
                              equal_nan=True), column
    # The indicators of the script: the windows open in these days, and with the rule that stops the coils while
    # they are open, no timestep has both
    rows = {name: rules.indicators(tmp_path / f'{name}_run' / 'run.csv', zones, 6)
            for name in ('stock', 'present', 'off')}
    assert rows['stock'] == rows['present']
    both = ('Windows open and cooling (h)', 'Windows open and heating (h)')
    assert rows['stock']['Rows'] == 3 * 24 * 6 and rows['stock']['Windows open (h)'] > 5
    assert sum(rows['stock'][name] for name in both) > 1
    assert rows['off']['Windows open (h)'] > 5 and [rows['off'][name] for name in both] == [0, 0]
