"""Tests of the argument ``mixed_mode_control`` ('default' or 'rule', :mod:`accim.sim.ems.mixed_mode_control`, which the
author asked for on 2026-12-27): the argument, the models that ``modify_accis`` and ``AddAccis`` write with each mode,
the check of ``verify_accim_simulation`` that follows the decisions of the rule (against its program in the Erl
interpreter) and, with EnergyPlus, what each mode does. The lines of the rule are in ``test_window_rule.py``."""
import inspect
import lzma
import re
import shutil
import warnings

import numpy as np
import pandas as pd
import pytest

from accim.sim.ems import hvac_off as off
from accim.sim.ems import mixed_mode_control as mmc
from accim.sim.ems import window_rule as wr

from . import test_window_rule as rule_tests
from ._mixed_mode import ACST, AHST, REPO, VST, programs_of, rules_study
from .test_comfort_hooks import SAMPLE_IDF, ZONES, _model, needs_energyplus, needs_idd

RULE, DEFAULT = dict(mixed_mode_control='rule'), dict(mixed_mode_control='default')
#: The arguments of AddAccis of these tests
ARGUMENTS = dict(script_type='vrf_mm', supply_air_temp_input_method='temperature difference', output_type='standard',
                 output_frequencies=['hourly'], keep_existing_outputs=False, energyplus_version='auto',
                 setpoint_type='temperature', comfort_standard=[1], category=[2], comfort_mode=[3], hvac_mode=[2],
                 ventilation_control=[2], confirm=True, verbose=False)


# The argument -------------------------------------------------------------------------------------------------------

def test_the_argument():
    from accim.sim.accis import AddAccis, modify_accis
    from accim.sim.ems.inputs import ZONE_ARGUMENTS, input_values

    assert mmc.CONTROLS == {'default': 0, 'rule': 1}
    # Without it, the programs that accim always had; modify_accis leaves each zone as it is
    assert inspect.signature(AddAccis.__init__).parameters['mixed_mode_control'].default == 'default'
    assert inspect.signature(modify_accis).parameters['mixed_mode_control'].default is None
    assert 'mixed_mode_control' in ZONE_ARGUMENTS
    # The names, or the codes that the parametric module gives
    for name, code in mmc.CONTROLS.items():
        assert mmc.check_control(name) == mmc.check_control(code) == mmc.check_control(float(code)) == name
    for wrong in (None, 2, 3, -1, 0.5, True, False, float('nan'), 'Rule', 'trial_and_lock', '1', ['rule']):
        with pytest.raises(ValueError, match="mixed_mode_control must be 'default' or 'rule'"):
            mmc.check_control(wrong)
    with pytest.raises(ValueError, match=r"\(zone 'Office'\), not 'x'\."):
        mmc.check_control('x', where='Office')
    # The input of a zone: none with 'default'
    assert mmc.control_inputs({}) == mmc.control_inputs(DEFAULT) == {}
    assert mmc.control_inputs(RULE) == input_values(RULE) == {'MixedModeCtrl': 1}
    assert mmc.control_inputs({}, {'MixedModeCtrl': 1}) == {'MixedModeCtrl': 1}
    assert mmc.control_inputs(DEFAULT, {'MixedModeCtrl': 1}) == {}


def test_the_trial_and_lock_is_not_an_argument_any_more():
    # The changeover with a trial and a lock was in the development of accim 1.2.0 from 2026-12-23 to 2026-12-28, and
    # in no published version: neither its mode nor its arguments are left
    from accim.sim import accis, apmv
    from accim.sim.ems.inputs import ZONE_ARGUMENTS

    for function in (accis.AddAccis.__init__, accis.modify_accis, accis.add_accis_to_idf, apmv.apply_apmv_setpoints,
                     apmv.apply_epmv_setpoints, apmv.apply_pmv_setpoints):
        assert not any('changeover' in name for name in inspect.signature(function).parameters), function
    assert not any('changeover' in name for name in ZONE_ARGUMENTS)


def test_the_fields_of_the_graphical_user_interface(tmp_path):
    from accim.gui import forms

    # The field of the tab of AddAccis is the argument, with its default, and a parameter of the tab of the parametric
    # study
    assert list(forms.MIXED_MODE_CONTROLS) == list(mmc.CONTROLS)
    assert forms.ADD_ACCIS_DEFAULTS['mixed_mode_control'] == 'default'
    for names in (forms.PREDEFINED_MODEL_PARAMETERS, forms.CUSTOM_MODEL_PARAMETERS, forms.HOOK_ACCIS_PARAMETERS):
        assert 'mixed_mode_control' in names
    form = dict(forms.ADD_ACCIS_DEFAULTS, folder=str(tmp_path), idfs=['model.idf'], script_type='vrf_mm')

    def arguments(**changed):
        return {name: value for name, value in forms.add_accis_arguments(dict(form, **changed)).items()
                if name in ('mixed_mode_control', off.ARGUMENT)}

    # 'default': the option of the HVAC system is of this mode
    assert arguments() == {}
    assert arguments(hvac_off_with_windows_open=True) == {off.ARGUMENT: True}
    for script_type in ('vrf_mm', 'ex_mm'):
        assert arguments(script_type=script_type, hvac_off_with_windows_open=True, **RULE) == RULE
    # It is of mixed mode: the other script types do not get it, whatever the field says
    for script_type in ('vrf_ac', 'ex_ac'):
        assert arguments(script_type=script_type, **RULE) == {}
    with pytest.raises(forms.FormError, match='pmv|PMV'):
        arguments(setpoint_type='pmv', **RULE)


# The models ---------------------------------------------------------------------------------------------------------

def _inputs(idf, zone):
    from accim.sim.ems.inputs import input_programs, read_inputs

    return {name: value for name, value in read_inputs(input_programs(idf)[zone]).items()
            if name in (mmc.INPUT, off.INPUT)}


def _windows(programs, zone):
    return [line[len('run SetWindowOperation_'):] for line in programs[f'RunACCIS_{zone}']
            if line.startswith('run SetWindowOperation_')]


def _values(idf):
    """The objects of a model, by type, whatever their order and that of the inputs."""
    return {object_type: sorted(sorted(str(value).strip() for value in obj.fieldvalues) for obj in objects)
            for object_type, objects in idf.idfobjects.items() if len(objects)}


def _names(idf, object_type):
    return {str(obj.Name) for obj in idf.idfobjects[object_type]}


def _save(idf, path):
    from accim.sim.accis import units_from_table

    with units_from_table():        # (eppy writes the same file in a fraction of the time)
        idf.saveas(str(path))


def _assert_mode(idf, zone, mode, stock, existing_hvac=False):
    """That a zone has the program, the sensors and the outputs of a mode, and none of the other."""
    programs, windows = programs_of(idf), _windows(programs_of(idf), zone)
    rule = mode == 'rule'
    # The programs of accim are the same: that of the rule runs after them
    assert programs[f'ApplyAST_{zone}'] == stock[f'ApplyAST_{zone}']
    for window in windows:
        assert programs[f'SetWindowOperation_{window}'] == stock[f'SetWindowOperation_{window}']
    run = programs[f'RunACCIS_{zone}']
    added = [f'run ApplyWindowRule_{zone}'] if rule else []
    assert [line for line in run if line not in stock[f'RunACCIS_{zone}']] == added
    if rule:
        assert programs[f'ApplyWindowRule_{zone}'] == wr.rule_program_lines(zone, windows, existing_hvac)
        # After those of the windows, whose decisions it replaces
        assert run.index(added[0]) > run.index(f'run SetWindowOperation_{windows[-1]}')
    assert (f'ApplyWindowRule_{zone}' in programs) == rule and f'ApplyHVACoff_{zone}' not in programs
    sensors, outputs = (_names(idf, f'EnergyManagementSystem:{kind}') for kind in ('Sensor', 'OutputVariable'))
    assert (f'{zone}_AirT' in sensors, f'{zone}_RadT' in sensors) == (rule, rule)
    own = {f'{output}_{zone}' for output in mmc.OUTPUTS.get(mode, ())}
    assert {f'{output}_{zone}' for of_mode in mmc.OUTPUTS.values() for output in of_mode} & outputs == own
    declared = {str(value) for variable in idf.idfobjects['EnergyManagementSystem:GlobalVariable']
                for value in variable.fieldvalues[1:]}
    assert ({f'{name}_{zone}' for name in (*wr.STATE, 'WinReason')} <= declared) == rule


@needs_idd
def test_modify_accis_changes_the_mode_of_each_zone(tmp_path):
    from accim.sim.accis import load_idf, modify_accis

    idf = _model(tmp_path, script_type='vrf_mm')
    # (the first call of modify_accis gives every zone the initial values of the arguments that nobody gave)
    modify_accis(idf, hvac_mode=2, ventilation_control=2)
    stock, objects = programs_of(idf), _values(idf)
    assert not mmc.has_control(idf)
    # What is not valid changes nothing, nor does 'default'
    for arguments in (dict(mixed_mode_control='windows'), dict(mixed_mode_control=2),
                      dict(RULE, zone_arguments={ZONES[0]: dict(mixed_mode_control='trial_and_lock')})):
        with pytest.raises(ValueError, match="mixed_mode_control must be 'default' or 'rule'"):
            modify_accis(idf, **arguments)
    modify_accis(idf, mixed_mode_control='default')
    assert _values(idf) == objects

    # A mode for each zone
    modify_accis(idf, zone_arguments={ZONES[0]: RULE})
    _assert_mode(idf, ZONES[0], 'rule', stock)
    _assert_mode(idf, ZONES[1], 'default', stock)
    assert _inputs(idf, ZONES[0]) == {'MixedModeCtrl': 1} and _inputs(idf, ZONES[1]) == {}
    assert programs_of(idf)[wr.INIT_PROGRAM] == wr.init_program_lines(ZONES[:1])
    managers = {str(manager.Name): str(manager.EnergyPlus_Model_Calling_Point)
                for manager in idf.idfobjects['EnergyManagementSystem:ProgramCallingManager']}
    assert managers[wr.INIT_PROGRAM] == 'BeginNewEnvironment'
    # None leaves each zone as it is, whatever else the call changes
    modify_accis(idf, max_wind_speed=50)
    assert _inputs(idf, ZONES[0]) == {'MixedModeCtrl': 1} and _inputs(idf, ZONES[1]) == {}
    # Written again, nothing changes; and the model is read with them
    given = _values(idf)
    mmc.set_mixed_mode_control_code(idf)
    assert _values(idf) == given
    _save(idf, tmp_path / 'modes.idf')
    again = load_idf(tmp_path / 'modes.idf')
    assert list(mmc.zones_with_control(again, 'rule')) == ZONES[:1]

    # The modes the other way round: nothing is left of those of before
    modify_accis(idf, zone_arguments={ZONES[0]: DEFAULT, ZONES[1]: RULE}, max_wind_speed=1000)
    _assert_mode(idf, ZONES[0], 'default', stock)
    _assert_mode(idf, ZONES[1], 'rule', stock)
    assert _inputs(idf, ZONES[0]) == {} and _inputs(idf, ZONES[1]) == {'MixedModeCtrl': 1}
    assert programs_of(idf)[wr.INIT_PROGRAM] == wr.init_program_lines(ZONES[1:])
    # ... and with 'default', the programs and the objects of before
    modify_accis(idf, mixed_mode_control='default')
    assert not mmc.has_control(idf) and programs_of(idf).keys() == stock.keys()
    for zone in ZONES:
        _assert_mode(idf, zone, 'default', stock)
        assert _inputs(idf, zone) == {}
    left, before = _values(idf), objects
    assert {key for key in left if left[key] != before.get(key)} <= {'ENERGYMANAGEMENTSYSTEM:PROGRAM',
                                                                    'ENERGYMANAGEMENTSYSTEM:GLOBALVARIABLE'}


@needs_idd
def test_the_option_of_the_hvac_system_is_of_the_default_mode(tmp_path):
    from accim.sim.accis import modify_accis

    # A zone with the option that gets the rule keeps its input, and the rule decides: its program runs after that of
    # the option
    idf = _model(tmp_path, script_type='vrf_mm')
    modify_accis(idf, hvac_mode=2, hvac_off_with_windows_open=True)
    with_option = programs_of(idf)
    modify_accis(idf, zone_arguments={ZONES[0]: RULE})
    run = programs_of(idf)[f'RunACCIS_{ZONES[0]}']
    assert run.index(f'run ApplyHVACoff_{ZONES[0]}') < run.index(f'run ApplyWindowRule_{ZONES[0]}')
    assert all(_inputs(idf, zone)[off.INPUT] == 1 for zone in ZONES)
    # Back with 'default', it has the option
    modify_accis(idf, mixed_mode_control='default')
    programs = programs_of(idf)
    assert programs.keys() == with_option.keys()
    assert all(sorted(programs[name]) == sorted(lines) for name, lines in with_option.items())


@needs_idd
def test_the_programs_that_are_not_those_of_accim_are_not_written_over(tmp_path):
    from accim.sim.accis import modify_accis
    from accim.sim.ems.programs import set_program_lines

    idf = _model(tmp_path, script_type='vrf_mm')
    modify_accis(idf, hvac_mode=2, ventilation_control=0)
    # A program of the second zone that is not that of accim: the call leaves the model as it was
    name = f'RunACCIS_{ZONES[1]}'
    lines = [line for line in programs_of(idf)[name] if not line.startswith('set ACST_')]
    set_program_lines(idf.getobject('EnergyManagementSystem:Program', name), lines)
    before = _values(idf)
    with pytest.raises(ValueError, match=f"zone '{ZONES[1]}' are not those of mixed mode"):
        modify_accis(idf, **RULE)
    assert _values(idf) == before
    # ... nor the models of accim 1.0.0, without the sensor of the design days that the program of the rule reads:
    # until the review of 2026-12-28 they got it, and EnergyPlus stopped
    sensor = idf.getobject('EnergyManagementSystem:Sensor', 'DesignDay')
    sensor.Name = 'Mine'
    with pytest.raises(ValueError, match=f"zone '{ZONES[0]}' are not those of mixed mode"):
        modify_accis(idf, zone_arguments={ZONES[0]: RULE})
    sensor.Name = 'DesignDay'
    assert _values(idf) == before
    # The zone whose programs are those of accim can still get it
    modify_accis(idf, zone_arguments={ZONES[0]: RULE})
    assert list(mmc.zones_with_control(idf, 'rule')) == ZONES[:1]
    assert programs_of(idf)[name] == lines
    # A sensor of the model with the name of one of these that reads another output
    idf.getobject('EnergyManagementSystem:Sensor',
                  f'{ZONES[0]}_RadT').OutputVariable_or_OutputMeter_Name = 'Zone Air Relative Humidity'
    with pytest.raises(ValueError, match=f'EMS sensor {ZONES[0]}_RadT that reads another output'):
        mmc.check_control_code(idf, {ZONES[0]: 'rule'})


@needs_idd
def test_the_rule_is_of_mixed_mode_and_of_the_zones_with_windows(tmp_path, monkeypatch):
    from accim.sim import accis
    from accim.sim.ems.programs import set_program_lines

    folders = [tmp_path / name for name in ('ac', 'mm')]
    for folder in folders:
        folder.mkdir()
    idf = _model(folders[0], script_type='vrf_ac')
    before = _values(idf)
    with pytest.raises(ValueError, match='need[s]? a model in mixed mode'):
        accis.modify_accis(idf, **RULE)
    assert _values(idf) == before
    accis.modify_accis(idf, mixed_mode_control='default')
    assert not mmc.has_control(idf)

    # A zone without windows that accim opens keeps its programs, with a warning
    idf = _model(folders[1], script_type='vrf_mm')
    accis.modify_accis(idf, hvac_mode=2)
    program = idf.getobject('EnergyManagementSystem:Program', f'RunACCIS_{ZONES[0]}')
    set_program_lines(program, [line for line in programs_of(idf)[f'RunACCIS_{ZONES[0]}']
                                if not line.startswith('run SetWindowOperation_')])
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        accis.modify_accis(idf, zone_arguments={ZONES[0]: RULE})
    assert any('no windows' in str(warning.message) for warning in caught)
    assert f'ApplyWindowRule_{ZONES[0]}' not in programs_of(idf)
    assert f'{ZONES[0]}_RadT' not in _names(idf, 'EnergyManagementSystem:Sensor')
    # A model with the ACCIS of an earlier version of accim (without the programs SetInputData_<zone>)
    monkeypatch.setattr(accis, 'input_programs', lambda idf: {})
    with pytest.raises(ValueError, match='earlier version of accim, which has no mixed_mode_control'):
        accis.modify_accis(idf, **RULE)


@needs_idd
def test_addaccis_writes_the_modes_in_its_output_idfs(tmp_path, monkeypatch):
    from accim.sim.accis import AddAccis, load_idf

    def run(name, **changed):
        folder = tmp_path / name
        folder.mkdir()
        shutil.copy(SAMPLE_IDF, folder / 'model.idf')
        monkeypatch.chdir(folder)
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            AddAccis(**{**ARGUMENTS, **changed})
        [path] = folder.glob('model[[]*.idf')
        return path.name, load_idf(path)

    name, idf = run('none')
    stock = programs_of(idf)
    # Without the argument, the output IDF has none of its objects
    assert not any(text in str(_values(idf)) for text in ('MixedModeCtrl', 'WindowRule', '_RadT'))
    for folder, given, modes in (
            ('rule', RULE, ('rule', 'rule')),
            ('one', dict(zone_arguments={'Block1:Zone2': RULE}), ('default', 'rule')),
            ('other', dict(RULE, zone_arguments={'Block1:Zone2': DEFAULT}), ('rule', 'default'))):
        other_name, idf = run(folder, **given)
        assert other_name == name
        for zone, mode in zip(ZONES, modes):
            _assert_mode(idf, zone, mode, stock)
            assert _inputs(idf, zone) == {'default': {}, 'rule': {'MixedModeCtrl': 1}}[mode]
        # Its outputs are requested at timestep frequency only
        requested = {str(output.Variable_Name) for output in idf.idfobjects['Output:Variable']}
        assert not any(output in text for text in requested for of_mode in mmc.OUTPUTS.values() for output in of_mode)
    _, idf = run('timestep', **RULE, output_frequencies=['hourly', 'timestep'])
    requested = [(str(output.Variable_Name), str(output.Reporting_Frequency).lower())
                 for output in idf.idfobjects['Output:Variable'] if 'Window Decision' in str(output.Variable_Name)]
    assert sorted(requested) == [(f'Window Decision_{zone}', 'timestep') for zone in sorted(ZONES)]

    # What is not valid is an error before anything is written
    folder = tmp_path / 'wrong'
    folder.mkdir()
    shutil.copy(SAMPLE_IDF, folder / 'model.idf')
    monkeypatch.chdir(folder)
    air_conditioned = dict(ARGUMENTS, script_type='vrf_ac', hvac_mode=[0], ventilation_control=[0])
    for mode in (RULE, dict(zone_arguments={'Block1:Zone1': RULE})):
        with pytest.raises(ValueError, match="'rule' needs mixed mode .*not 'vrf_ac'"):
            AddAccis(**air_conditioned, **mode)
        with pytest.raises(ValueError, match="need(s)? setpoint_type 'temperature'"):
            AddAccis(**dict(ARGUMENTS, setpoint_type='pmv'), **mode)
    with pytest.raises(ValueError, match='mixed_mode_control must be'):
        AddAccis(**ARGUMENTS, mixed_mode_control='x')
    assert [path.name for path in folder.iterdir()] == ['model.idf']
    # In HVAC modes 0 and 1 it acts in no timestep
    with pytest.warns(UserWarning, match=r'mixed_mode_control acts in HVAC mode 2 \(mixed mode\) only'):
        AddAccis(**dict(ARGUMENTS, hvac_mode=[0], ventilation_control=[0]), **RULE)


@needs_idd
@pytest.mark.parametrize('ventilation_control', [0, 4])
def test_a_second_call_requests_its_outputs_at_timestep_frequency_only(tmp_path, ventilation_control):
    # add_accis_to_idf requests all the outputs of the EMS of the model, which has those of 'rule' and of ventilation
    # control 4 in a second call: until 2026-12-29 it requested them at the other frequencies too, whose averages say
    # nothing
    from accim.sim.accis import add_accis_to_idf, load_idf, modify_accis

    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    idf = load_idf(tmp_path / 'model.idf')
    arguments = dict(script_type='vrf_mm', supply_air_temp_input_method='temperature difference',
                     output_type='standard', output_frequencies=['timestep', 'hourly'], keep_existing_outputs=False,
                     setpoint_type='temperature', verbose=False)

    def requested(frequency):
        return {str(output.Variable_Name) for output in idf.idfobjects['Output:Variable']
                if str(output.Reporting_Frequency).lower() == frequency}

    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(idf, **arguments)
        modify_accis(idf, comfort_standard=1, category=2, comfort_mode=3, hvac_mode=2,
                     ventilation_control=ventilation_control, **RULE)
        own = {name for name in requested('timestep') if name.startswith(mmc.TIMESTEP_OUTPUTS)}
        assert len(own) == len(ZONES) * {0: 3, 4: 6}[ventilation_control] and not own & requested('hourly')
        add_accis_to_idf(idf, **arguments)
    assert own <= requested('timestep') and not own & requested('hourly')
    # The others are requested at both frequencies
    assert {f'Adaptive Cooling Setpoint Temperature_{zone}' for zone in ZONES} <= requested('hourly')


# The check of verify_accim_simulation, against the program ----------------------------------------------------------

def _drift(steps, seed):
    """The temperatures of a zone that drifts around its setpoints, and the outdoor air."""
    rng = np.random.default_rng(seed)
    operative, outdoor = np.empty(steps), np.empty(steps)
    level, air = 27.0, 22.0
    for step in range(steps):
        level = operative[step] = float(np.clip(level + rng.uniform(-0.6, 0.6), 20.5, 29.0))
        air = outdoor[step] = float(np.clip(air + rng.uniform(-0.8, 0.8), 9.0, 30.0))
    return rng, operative, outdoor


def _read(operative, outdoor, **others):
    count = len(operative)
    values = dict(operative=operative.copy(), outdoor=outdoor, cooling_setpoint=np.full(count, ACST),
                  heating_setpoint=np.full(count, AHST), cooling_setpoint_no_tolerance=np.full(count, ACST + 0.1),
                  ventilation_setpoint=np.full(count, VST), minimum_outdoor=np.full(count, 10.0), MaxWindSpeed=10.0,
                  MinTempDiffVOF=1.0, MaxTempDiffVOF=6.0, **others)
    return values, values['wind'] <= 10.0


@pytest.mark.parametrize('existing_hvac', [False, True])
@pytest.mark.parametrize('control, minimum_factor', [(0, 0.25), (2, 0.25), (2, 0.0)])


def test_the_check_expects_what_the_rule_decides(existing_hvac, control, minimum_factor):
    from accim.utils.verification import _factor_if_open, _rule_ventilates, _window_opening

    steps = 5000
    rng, operative, outdoor = _drift(steps, 20261228)
    radiant = operative + rng.uniform(-0.8, 1.6, steps)
    air = 2 * operative - radiant
    wind, occupants = rng.uniform(0, 10.6, steps), (rng.random(steps) < 0.95).astype(float)
    design_day = (rng.random(steps) < 0.01).astype(float)
    cooling = np.where((operative > 27.0) & (rng.random(steps) < 0.7), 900.0, 0.0)
    heating = np.where((cooling == 0) & (rng.random(steps) < 0.1), 300.0, 0.0)
    erl = rule_tests._rule(existing_hvac)
    found, reasons = np.empty(steps), np.empty(steps)
    for step in range(steps):
        found[step] = rule_tests._timestep(
            erl, operative[step], outdoor[step], radiant[step], air[step], cooling=cooling[step], heating=heating[step],
            occupants=occupants[step], wind=wind[step], control=float(control), design_day=design_day[step],
            minimum_factor=minimum_factor)[3]
        reasons[step] = erl.get('WinReason_Z')
    assert set(reasons) == {0, 1, 2, 3, 4, 5, 6} and (reasons == 1).sum() > 200
    values, calm = _read(operative, outdoor, wind=wind, occupants=occupants, design_day=design_day, radiant=radiant,
                         air=air, hvac_off=(cooling == 0) & (heating == 0), MultiplierVOF=minimum_factor)
    factor = _factor_if_open(control, values)
    control_values = dict(cooled=cooling, heated=heating, found=found, factor=factor, hours=rule_tests.STEP)
    values['operative'][0] = np.nan
    ventilates, checked, expected = _rule_ventilates(values, calm, control_values)
    # What it expects is what the programs did, and it says what it does not know: the first timesteps, until an
    # opening is measured
    opening = _window_opening(2, control, values, (ventilates, checked))
    compared = np.isfinite(opening)
    assert not checked[0] and compared.mean() > 0.98 and compared[steps // 2:].all()
    np.testing.assert_allclose(opening[compared], found[compared], atol=1e-12)
    known = np.isfinite(expected)
    assert known.mean() > 0.95
    np.testing.assert_array_equal(expected[known], reasons[known])
    # A window of the outputs that does not follow the rule is seen
    closed = found.copy()
    closed[np.flatnonzero(found > 0)[100]] = 0.0
    ventilates, checked, _ = _rule_ventilates(values, calm, dict(control_values, found=closed))
    opening = _window_opening(2, control, values, (ventilates, checked))
    assert np.nansum(np.abs(opening - closed) > 1e-9) >= 1
    # Where it does not know what the rule decides, it takes the decision that the EMS reports, if the outputs have it:
    # it checks every timestep but the first one, whose previous one is of the warm-up days
    reported = dict(values, decision=reasons)
    opening = _window_opening(2, control, reported, _rule_ventilates(values, calm, control_values)[:2])
    np.testing.assert_allclose(opening[1:], found[1:], atol=1e-12)
    # So it sees a zone whose windows never open, which had no mismatches: in all the timesteps in which the rule opens
    # them but a few, where it takes them for closed in the previous one, as they are, and knows that it would not
    ventilates, checked, _ = _rule_ventilates(values, calm, dict(control_values, found=np.zeros(steps)))
    opening = _window_opening(2, control, reported, (ventilates, checked))
    np.testing.assert_allclose(opening[~checked][1:], found[~checked][1:], atol=1e-12)
    assert (np.abs(opening - found)[1:] > 1e-12).mean() < 0.02 and (opening > 0).sum() > 200
    # ... and without that decision, once they have been closed for the hours after which the rule forgets what kept
    # them so (since 2026-12-31: until then, never)
    alone, hours = _window_opening(2, control, values, (ventilates, checked)), round(wr.FORGETS_AFTER / rule_tests.STEP)
    assert not np.nansum(alone[:hours]) and (alone[hours:] > 0).sum() > 200
    # An environment that begins at any timestep, with the state of the programs there
    for first in range(1, steps - 600, 97):
        last = first + 600
        period = {name: (value[first:last].copy() if isinstance(value, np.ndarray) else value)
                  for name, value in values.items()}
        period['operative'][0] = np.nan
        own = {name: (value[first:last] if isinstance(value, np.ndarray) else value)
               for name, value in control_values.items()}
        ventilates, checked, expected = _rule_ventilates(period, calm[first:last], own)
        opening = _window_opening(2, control, period, (ventilates, checked))
        compared, known = np.isfinite(opening), np.isfinite(expected)
        np.testing.assert_allclose(opening[compared], found[first:last][compared], atol=1e-12, err_msg=str(first))
        np.testing.assert_array_equal(expected[known], reasons[first:last][known], err_msg=str(first))
        assert compared.mean() > 0.5, first


@needs_idd
def test_check_2_of_the_windows_that_never_open(tmp_path):
    # What the rule measures in each opening is not in the outputs if it was in the warm-up days: until the first
    # opening, check 2 does not know what it decides if that matters, and it takes the decision that the EMS reports.
    # Until 2026-12-29 it did not compare those timesteps, and a zone whose windows never open had no mismatches
    from accim.sim.accis import modify_accis
    from accim.utils.verification import _window_mismatches

    from .test_verification import _frame, _timestamps, _window_surfaces, _zone_columns

    model = _model(tmp_path, script_type='vrf_mm')
    modify_accis(model, ventilation_control=0, **RULE)
    timestamps, surfaces = _timestamps(begin='05/07', days=1), _window_surfaces(model)
    rows = len(timestamps)
    columns, decision = _zone_columns(rows), np.full(rows, 3.0)
    decision[[0, 50, 51]] = 1.0
    for zone in ZONES:
        columns[('EMS', f'Adaptive Heating Setpoint Temperature_{zone}', 'C')] = np.full(rows, 20.0)
        for output in ('Mean Radiant Temperature', 'Air Temperature'):
            columns[('EMS', f'{output} Read by the EMS_{zone}', 'C')] = np.full(rows, 25.0)
    for surface in surfaces.values():
        columns[(surface.upper(), 'AFN Surface Venting Window or Door Opening Factor', '')] = np.zeros(rows)

    def check(columns):
        mismatches, lines = _window_mismatches(model, {'Timestep': _frame(timestamps, columns)}, 1e-3)
        return {(row['zone_or_window'], row['timestep'], row['value_expected']) for row in mismatches}, lines

    mismatches, lines = check(columns)
    assert not mismatches and sum('not checked' in line and 'is not known in any' in line for line in lines) == 6
    mismatches, lines = check({**columns, ('EMS', f'Window Decision_{ZONES[0]}', ''): decision})
    windows = [window for window in surfaces if window.startswith(ZONES[0])]
    assert len(windows) == 3 and mismatches == {
        (window, timestamps[row].strip(), 1.0) for window in windows for row in (50, 51)}
    assert sum(f'2 mismatch(es) in {rows - 1} timesteps; open in 0' in line for line in lines) == 3
    assert sum('is not known in any' in line for line in lines) == 3


# EnergyPlus -----------------------------------------------------------------------------------------------------------

def _zone_frame(frame, zone, key):
    """What each mode does in a zone, from its outputs at timestep frequency."""
    def column(*texts):
        [name] = [name for name in frame.columns if name.strip().endswith('(TimeStep)')
                  and all(text.upper() in name.upper() for text in texts)]
        return frame[name].to_numpy(dtype=float)

    openings = [name for name in frame.columns if 'AFN SURFACE VENTING WINDOW OR DOOR OPENING FACTOR' in name.upper()
                and name.upper().startswith(key.upper() + '_WALL') and name.strip().endswith('(TimeStep)')]
    assert openings, key
    return pd.DataFrame(dict(
        operative=column(f'{key}:Zone Operative Temperature'), opened=(frame[openings] > 0).any(axis=1),
        cooling=column(f'{key} ', 'Cooling Coil Total Cooling Rate'),
        heating=column(f'{key} ', 'Heating Coil Heating Rate'),
        occupants=column(f'People Occupant Count_{zone}'), low=column(f'Adaptive Heating Setpoint Temperature_{zone}'),
        high=column(f'Adaptive Cooling Setpoint Temperature_{zone}'),
        middle=column(f'Ventilation Setpoint Temperature_{zone}')))


@needs_energyplus
def test_the_modes_in_energyplus(tmp_path):
    # The sample model in Seville, 20 to 22 February, EN 16798-1 category II, HVAC mode 2 and ventilation control 0
    # (EnergyPlus 25.1): what the author asked for. With the rule the windows take over from the coils, which have no
    # load in any timestep with them open, they save cooling, and the zones do not go above their cooling setpoint with
    # them open but by 0.07 K in one timestep, after which they close; with 'default' the windows never follow the
    # cooling
    from accim.sim.accis import load_idf, modify_accis

    from .test_hvac_off import _run

    rules = rules_study()
    model = _model(tmp_path, script_type='vrf_mm')
    run_period = model.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 2, 20
    run_period.End_Month, run_period.End_Day_of_Month = 2, 22
    modify_accis(model, ventilation_control=0, min_outdoor_temp_offset=50, max_wind_speed=50)
    rules.add_timestep_outputs(model)
    zones = rules.mixed_mode_zones(model)
    _save(model, tmp_path / 'default.idf')
    model = load_idf(tmp_path / 'default.idf')
    modify_accis(model, mixed_mode_control='rule')
    _save(model, tmp_path / 'rule.idf')
    _run(tmp_path, list(mmc.CONTROLS))
    rows = {name: rules.indicators(tmp_path / name / 'run.csv', zones, 6) for name in mmc.CONTROLS}
    assert rows['rule']['Windows open (h)'] > rows['default']['Windows open (h)'] + 2
    assert rows['rule']['Windows open and cooling (h)'] == rows['rule']['Windows open and heating (h)'] == 0
    assert rows['rule']['Cooling coils (kWh)'] < 0.95 * rows['default']['Cooling coils (kWh)']
    changes = {}
    for name in mmc.CONTROLS:
        frame = pd.read_csv(tmp_path / name / 'run.csv')
        frame.columns = [column.strip() for column in frame.columns]
        changes[name] = 0
        for zone, key in zip(ZONES, ('BLOCK1:ZONE1', 'BLOCK1:ZONE2')):
            own = _zone_frame(frame, zone, key)
            before = own.shift(1)
            taken = own.opened & ~before.opened.fillna(True).astype(bool) & (before.cooling > 0)
            changes[name] += int(taken.sum())
            if name == 'rule':
                assert (own.operative - own.high)[own.opened & (own.occupants > 0)].max() < 0.1, zone
    assert changes['default'] == 0 and changes['rule'] >= 4


@needs_energyplus
def test_the_windows_open_again_after_a_bad_measurement_in_energyplus(tmp_path, capsys):
    # A sample house in Seville, 1 to 5 January (EN 16798-1 category III, always occupied, HVAC mode 2, ventilation
    # control 0): on the 2nd, the windows of its two floors open for ten minutes at 15:00, in which the surfaces fall
    # 3.6 and 4.0 K. With that measurement they did not open again in this run until 2026-12-31, and the same happened
    # in a year on 13 January; now it is forgotten, and they are open for 22 hours on the 4th and the 5th. Check 2 of
    # verify_accim_simulation expects it
    from accim.sim.accis import add_accis_to_idf, load_idf, modify_accis
    from accim.utils.outputs import read_eso_using_readvarseso
    from accim.utils.verification import verify_accim_simulation

    from .golden_master import runner
    from .test_verification import _energyplus, _run_energyplus

    building = load_idf(str(runner.copy_input_model('osmresschvent', tmp_path)))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(building, script_type='vrf_mm', supply_air_temp_input_method='temperature difference',
                         output_type='detailed', output_frequencies=['timestep'], keep_existing_outputs=False,
                         setpoint_type='temperature', verbose=False)
        modify_accis(building, comfort_standard=1, category=3, comfort_mode=3, hvac_mode=2, ventilation_control=0,
                     min_outdoor_temp_offset=50, max_wind_speed=50, **RULE)
        eso, model = _run_energyplus(tmp_path, building, (1, 1), (1, 5))
        result = verify_accim_simulation(str(eso), str(model), eplus_install_dir=str(_energyplus()))
        frame = read_eso_using_readvarseso(str(eso), eplus_install_dir=str(_energyplus()))['data']['Timestep']
    output = capsys.readouterr().out
    assert result.empty, output
    decisions = {column[1]: frame[column].to_numpy() for column in frame.columns
                 if str(column[1]).startswith('Window Decision_')}
    assert len(decisions) == 2
    day = 24 * 6
    for name, decision in decisions.items():
        opened = np.flatnonzero(decision == 1)
        assert list(opened[(opened >= day) & (opened < 3 * day)]) == [day + 15 * 6], name
        assert (opened >= 3 * day).sum() > 120, name


@needs_energyplus
def test_the_rule_with_the_existing_hvac_systems_in_energyplus(tmp_path):
    # The sample model with PTACs ('ex_mm'), the rule in a zone and 'default' in the other, HVAC mode 2 and ventilation
    # control 2, 20 to 22 February in Seville: the PTAC of the zone with the rule neither cools nor heats with its
    # windows open
    from accim.sim.accis import add_accis_to_idf, modify_accis

    from ._optional import read_model
    from .test_hvac_off import _coils, _run

    source = tmp_path / 'exptac.idf'
    source.write_bytes(lzma.decompress(
        (REPO / 'tests' / 'core' / 'golden_master' / 'inputs' / 'exptac.idf.xz').read_bytes()))
    model = read_model(source)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(model, script_type='ex_mm', output_type='standard', output_frequencies=['timestep'],
                         keep_existing_outputs=False, setpoint_type='temperature', verbose=False)
    run_period = model.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 2, 20
    run_period.End_Month, run_period.End_Day_of_Month = 2, 22
    modify_accis(model, comfort_standard=1, category=2, comfort_mode=3, hvac_mode=2, ventilation_control=2,
                 min_outdoor_temp_offset=50, max_wind_speed=50)
    stock = programs_of(model)
    for name in ('Cooling Coil Total Cooling Rate', 'Heating Coil Heating Rate',
                 'AFN Surface Venting Window or Door Opening Factor'):
        model.newidfobject('Output:Variable', Key_Value='*', Variable_Name=name, Reporting_Frequency='Timestep')
    modify_accis(model, zone_arguments={ZONES[0]: RULE})
    for zone, mode in zip(ZONES, ('rule', 'default')):
        _assert_mode(model, zone, mode, stock, existing_hvac=True)
    _save(model, tmp_path / 'modes.idf')
    _run(tmp_path, ['modes'], processes=1)
    frame = pd.read_csv(tmp_path / 'modes' / 'run.csv')
    frame.columns = [column.strip() for column in frame.columns]
    opened, loaded = _coils(frame, ('BLOCK1:ZONE1_WALL', 'OPENING FACTOR'), (('BLOCK1:ZONE1 ', 'COIL', 'RATE'),))
    assert opened.sum() > 6 and loaded.sum() > 20 and not (opened & loaded).any()


@needs_energyplus
def test_the_verification_of_a_simulation_with_the_modes(tmp_path, capsys):
    # A simulation of three days with the rule in a zone and 'default' in the other, with the option of the HVAC system
    # off, HVAC mode 2 and ventilation control 2, the detailed outputs at timestep frequency: verify_accim_simulation
    # expects the opening factor of every window, the decision of the zone with the rule and the thermostat of both, in
    # every timestep that it checks
    from accim.utils.verification import verify_accim_simulation

    from .test_verification import _add_accis, _energyplus, _run_energyplus, _window_surfaces

    building = _add_accis(tmp_path, 'timestep', {'Block1:Zone1': RULE, 'Block1:Zone2': {off.ARGUMENT: True}},
                          script_type='vrf_mm', output_type='detailed', comfort_standard=[1], category=[2],
                          comfort_mode=[3], hvac_mode=[2], ventilation_control=[2])
    surfaces = _window_surfaces(building)
    eso, model = _run_energyplus(tmp_path, building, (2, 20), (2, 22))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        result = verify_accim_simulation(str(eso), str(model), eplus_install_dir=str(_energyplus()))
    output = capsys.readouterr().out
    assert '** Severe' not in (tmp_path / 'out' / 'run.err').read_text(errors='replace')
    assert result.empty and len(surfaces) == 6, output
    for window, surface in surfaces.items():
        [line] = [line for line in output.splitlines() if line.startswith(f"  '{window}' Check2_OpeningFactor")]
        checked, opened = map(int, re.search(r': 0 mismatch\(es\) in (\d+) timesteps; open in (\d+)$', line).groups())
        rule = surface.upper().split('_WALL')[0].endswith('ZONE1')
        assert ("with mixed_mode_control='rule' in its zone" in line) == rule
        assert checked > 200 and opened > 6, line
    [line] = [line for line in output.splitlines() if line.startswith(f"  '{ZONES[0]}' Check2_WindowDecision")]
    assert int(re.search(r': 0 mismatch\(es\) in (\d+) timesteps', line).group(1)) > 200, line
    # The coils are off with the windows open in both zones
    assert all(any(f"'{zone}' Check2_CoilsOff" in line and ': 0 mismatch(es)' in line for line in output.splitlines())
               for zone in ZONES), output
