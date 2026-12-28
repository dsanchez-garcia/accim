"""Tests of the argument ``mixed_mode_control`` ('default', 'rule' or 'trial_and_lock',
:mod:`accim.sim.ems.mixed_mode_control`, which the author asked for on 2026-12-27): the argument and those of the trial
and lock, the models that ``modify_accis`` and ``AddAccis`` write with each mode, the checks of
``verify_accim_simulation`` that follow their decisions (against the programs in the Erl interpreter) and, with
EnergyPlus, what each mode does. The lines of the programs are in ``test_window_rule.py`` and ``test_changeover.py``."""
import inspect
import itertools
import lzma
import re
import shutil
import warnings

import numpy as np
import pandas as pd
import pytest

from accim.sim.ems import changeover as ch
from accim.sim.ems import hvac_off as off
from accim.sim.ems import mixed_mode_control as mmc
from accim.sim.ems import program_lines as pl
from accim.sim.ems import window_rule as wr

from . import test_changeover as trial_tests
from . import test_window_rule as rule_tests
from .test_changeover import ACST, AHST, REPO, VST, _programs, _study
from .test_comfort_hooks import EPW, SAMPLE_IDF, ZONES, _model, needs_energyplus, needs_idd

RULE, TRIAL = dict(mixed_mode_control='rule'), dict(mixed_mode_control='trial_and_lock')
#: The inputs of the trial and lock with its defaults
TRIAL_INPUTS = dict(MixedModeCtrl=2, ChangeoverTempDiff=2, ChangeoverLockTime=60, ChangeoverTrialTime=20,
                    ChangeoverTrialTol=0.5, ChangeoverMaxACH=0)
#: The arguments of AddAccis of these tests
ARGUMENTS = dict(script_type='vrf_mm', supply_air_temp_input_method='temperature difference', output_type='standard',
                 output_frequencies=['hourly'], keep_existing_outputs=False, energyplus_version='auto',
                 setpoint_type='temperature', comfort_standard=[1], category=[2], comfort_mode=[3], hvac_mode=[2],
                 ventilation_control=[2], confirm=True, verbose=False)


# The argument -------------------------------------------------------------------------------------------------------

def test_the_argument():
    from accim.sim.accis import AddAccis, modify_accis
    from accim.sim.ems.inputs import ZONE_ARGUMENTS, input_values

    assert mmc.CONTROLS == {'default': 0, 'rule': 1, 'trial_and_lock': 2}
    # Without it, the programs that accim always had; modify_accis leaves each zone as it is
    assert inspect.signature(AddAccis.__init__).parameters['mixed_mode_control'].default == 'default'
    assert inspect.signature(modify_accis).parameters['mixed_mode_control'].default is None
    for function in (AddAccis.__init__, modify_accis):
        assert all(inspect.signature(function).parameters[name].default is None for name in ch.ARGUMENTS)
    assert {'mixed_mode_control', *ch.ARGUMENTS} <= set(ZONE_ARGUMENTS)
    # The names, or the codes that the parametric module gives
    for name, code in mmc.CONTROLS.items():
        assert mmc.check_control(name) == mmc.check_control(code) == mmc.check_control(float(code)) == name
    for wrong in (None, 3, -1, 0.5, True, False, float('nan'), 'Rule', 'trial', '1', ['rule']):
        with pytest.raises(ValueError, match="mixed_mode_control must be 'default', 'rule' or 'trial_and_lock'"):
            mmc.check_control(wrong)
    with pytest.raises(ValueError, match=r"\(zone 'Office'\), not 'x'\."):
        mmc.check_control('x', where='Office')
    # The inputs of a zone: none with 'default'
    assert mmc.control_inputs({}) == mmc.control_inputs({'mixed_mode_control': 'default'}) == {}
    assert mmc.control_inputs(RULE) == input_values(RULE) == {'MixedModeCtrl': 1}
    assert mmc.control_inputs(TRIAL) == input_values(TRIAL) == TRIAL_INPUTS
    assert mmc.control_inputs({}, {'MixedModeCtrl': 1}) == {'MixedModeCtrl': 1}
    assert mmc.control_inputs({'mixed_mode_control': 'default'}, TRIAL_INPUTS) == {}


def test_the_arguments_of_the_trial_and_lock_are_of_that_mode_only():
    message = "only mixed_mode_control='trial_and_lock' has these arguments"
    lock = dict(changeover_lock_time=30)
    # A new model: the mode of the call, and those of its zones
    for arguments in (lock, {**RULE, **lock}, {'mixed_mode_control': 'default', **lock}):
        with pytest.raises(ValueError, match=rf'^changeover_lock_time: {message}, and no zone has it'):
            mmc.check_arguments_of_zones(arguments, {})
    mmc.check_arguments_of_zones({**TRIAL, **lock}, {})
    mmc.check_arguments_of_zones(lock, {'A': TRIAL})
    mmc.check_arguments_of_zones({}, {'A': {**TRIAL, **lock}})
    mmc.check_arguments_of_zones(TRIAL, {'A': RULE, 'B': lock})
    for shared, zones, zone, mode in (({}, {'A': lock}, 'A', 'default'), (TRIAL, {'A': {**RULE, **lock}}, 'A', 'rule'),
                                      (RULE, {'A': lock}, 'A', 'rule')):
        with pytest.raises(ValueError, match=f'{message}, and the zone {zone!r} has {mode!r}'):
            mmc.check_arguments_of_zones(shared, zones)
    # The zones of a model keep what the call does not give
    current = {'A': TRIAL_INPUTS, 'B': {'MixedModeCtrl': 1}, 'C': {}}
    mmc.check_arguments_of_zones(lock, {}, current)
    mmc.check_arguments_of_zones({}, {'A': lock}, current)
    for shared, zones in (({}, {'B': lock}), ({}, {'C': lock}), ({**RULE, **lock}, {}), (lock, {'A': RULE})):
        with pytest.raises(ValueError, match=message):
            mmc.check_arguments_of_zones(shared, zones, current)
    with pytest.raises(ValueError, match=r"changeover_lock_time must be 0 or more \(zone 'A'\)"):
        mmc.check_arguments_of_zones({}, {'A': {**TRIAL, 'changeover_lock_time': -1}})


def test_the_fields_of_the_graphical_user_interface(tmp_path):
    from accim.gui import forms

    # The fields of the tab of AddAccis are the arguments, with their defaults, and the parameters of the tab of the
    # parametric study
    assert forms.MIXED_MODE_CONTROLS == tuple(mmc.CONTROLS) or list(forms.MIXED_MODE_CONTROLS) == list(mmc.CONTROLS)
    assert list(forms.CHANGEOVER_FIELDS) == list(ch.ARGUMENTS)
    assert tuple(forms.CHANGEOVER_PARAMETERS) == ('mixed_mode_control', *ch.ARGUMENTS)
    assert forms.ADD_ACCIS_DEFAULTS['mixed_mode_control'] == 'default'
    assert all(float(forms.ADD_ACCIS_DEFAULTS[name]) == ch.DEFAULTS[name] for name in ch.ARGUMENTS)
    of_the_modes = {'mixed_mode_control', off.ARGUMENT, *ch.ARGUMENTS}
    form = dict(forms.ADD_ACCIS_DEFAULTS, folder=str(tmp_path), idfs=['model.idf'], script_type='vrf_mm')

    def arguments(**changed):
        return {name: value for name, value in forms.add_accis_arguments(dict(form, **changed)).items()
                if name in of_the_modes}

    # 'default': the option of the HVAC system is of this mode; and the fields of the trial and lock are of that one
    assert arguments() == {}
    assert arguments(hvac_off_with_windows_open=True, changeover_lock_time='x') == {off.ARGUMENT: True}
    assert arguments(mixed_mode_control='rule', hvac_off_with_windows_open=True, changeover_lock_time='x') == RULE
    changed = dict(TRIAL, changeover_temp_diff=' 1.5 ', changeover_lock_time='0', changeover_max_air_changes='',
                   hvac_off_with_windows_open=True)
    for script_type in ('vrf_mm', 'ex_mm'):
        # (an empty field is left to the default of AddAccis)
        assert arguments(script_type=script_type, **changed) == dict(
            TRIAL, changeover_temp_diff=1.5, changeover_lock_time=0, changeover_trial_time=20,
            changeover_trial_tolerance=0.5)
    # They are of mixed mode: the other script types do not get them, whatever the fields say
    for script_type in ('vrf_ac', 'ex_ac'):
        assert arguments(script_type=script_type, **changed) == {}
    for values, message in ((dict(TRIAL, changeover_temp_diff='-1'), 'changeover_temp_diff must be 0 or more'),
                            (dict(TRIAL, changeover_lock_time='x'), "changeover_lock_time: 'x' is not a number"),
                            (dict(RULE, setpoint_type='pmv'), 'pmv|PMV')):
        with pytest.raises(forms.FormError, match=message):
            arguments(**values)


# The models ---------------------------------------------------------------------------------------------------------

def _inputs(idf, zone):
    from accim.sim.ems.inputs import input_programs, read_inputs

    names = (mmc.INPUT, off.INPUT, *ch.INPUTS)
    return {name: value for name, value in read_inputs(input_programs(idf)[zone]).items() if name in names}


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
    """That a zone has the programs, the sensors and the outputs of a mode, and none of the others."""
    programs, windows = _programs(idf), _windows(_programs(idf), zone)
    trial = mode == 'trial_and_lock'
    assert programs[f'ApplyAST_{zone}'] == (ch.zone_program_lines(zone, existing_hvac) if trial
                                            else stock[f'ApplyAST_{zone}'])
    for window in windows:
        assert programs[f'SetWindowOperation_{window}'] == (
            ch.window_program_lines(window, zone, existing_hvac) if trial else stock[f'SetWindowOperation_{window}'])
    run = programs[f'RunACCIS_{zone}']
    added = {'default': [], 'rule': [f'run ApplyWindowRule_{zone}'], 'trial_and_lock': [f'run ApplyHVACoff_{zone}']}
    assert [line for line in run if line not in stock[f'RunACCIS_{zone}']] == added[mode]
    if mode == 'rule':
        assert programs[f'ApplyWindowRule_{zone}'] == wr.rule_program_lines(zone, windows, existing_hvac)
        # After those of the windows, whose decisions it replaces
        assert run.index(added[mode][0]) > run.index(f'run SetWindowOperation_{windows[-1]}')
    elif trial:
        assert programs[f'ApplyHVACoff_{zone}'] == off.program_lines(zone, windows, trial_and_lock=True)
    assert (f'ApplyWindowRule_{zone}' in programs) == (mode == 'rule')
    assert (f'ApplyHVACoff_{zone}' in programs) == trial
    sensors, outputs = (_names(idf, f'EnergyManagementSystem:{kind}') for kind in ('Sensor', 'OutputVariable'))
    assert (f'{zone}_AirT' in sensors, f'{zone}_RadT' in sensors) == (mode == 'rule', mode != 'default')
    own = {f'{output}_{zone}' for output in mmc.OUTPUTS.get(mode, ())}
    assert {f'{output}_{zone}' for of_mode in mmc.OUTPUTS.values() for output in of_mode} & outputs == own
    declared = {str(value) for variable in idf.idfobjects['EnergyManagementSystem:GlobalVariable']
                for value in variable.fieldvalues[1:]}
    assert ({f'{name}_{zone}' for name in ch.STATE} <= declared) == trial
    assert ({f'{name}_{zone}' for name in (*wr.STATE, 'WinReason')} <= declared) == (mode == 'rule')


@needs_idd
def test_modify_accis_changes_the_mode_of_each_zone(tmp_path):
    from accim.sim.accis import load_idf, modify_accis

    idf = _model(tmp_path, script_type='vrf_mm')
    # (the first call of modify_accis gives every zone the initial values of the arguments that nobody gave)
    modify_accis(idf, hvac_mode=2, ventilation_control=2)
    stock, objects = _programs(idf), _values(idf)
    assert not mmc.has_control(idf)
    # What is not valid changes nothing, nor does 'default'
    for arguments, message in ((dict(changeover_lock_time=30), "only mixed_mode_control='trial_and_lock' has"),
                               (dict(RULE, changeover_temp_diff=2), "only mixed_mode_control='trial_and_lock' has"),
                               (dict(TRIAL, changeover_temp_diff=-1), 'changeover_temp_diff must be 0 or more'),
                               (dict(mixed_mode_control='windows'), "mixed_mode_control must be 'default', 'rule'"),
                               (dict(zone_arguments={ZONES[0]: dict(RULE, changeover_trial_time=5)}), 'has these')):
        with pytest.raises(ValueError, match=message):
            modify_accis(idf, **arguments)
    modify_accis(idf, mixed_mode_control='default')
    assert _values(idf) == objects

    # A mode for each zone
    modify_accis(idf, zone_arguments={ZONES[0]: RULE, ZONES[1]: dict(TRIAL, changeover_lock_time=30)})
    _assert_mode(idf, ZONES[0], 'rule', stock)
    _assert_mode(idf, ZONES[1], 'trial_and_lock', stock)
    assert _inputs(idf, ZONES[0]) == {'MixedModeCtrl': 1}
    assert _inputs(idf, ZONES[1]) == dict(TRIAL_INPUTS, ChangeoverLockTime=30)
    programs = _programs(idf)
    assert programs[wr.INIT_PROGRAM] == wr.init_program_lines(ZONES[:1])
    assert programs[ch.INIT_PROGRAM] == ch.init_program_lines(ZONES[1:])
    managers = {str(manager.Name): str(manager.EnergyPlus_Model_Calling_Point)
                for manager in idf.idfobjects['EnergyManagementSystem:ProgramCallingManager']}
    assert managers[wr.INIT_PROGRAM] == managers[ch.INIT_PROGRAM] == 'BeginNewEnvironment'
    # The arguments of the trial and lock alone change the zones that have it; and None leaves each zone as it is
    modify_accis(idf, changeover_trial_time=30, max_wind_speed=50)
    assert _inputs(idf, ZONES[1]) == dict(TRIAL_INPUTS, ChangeoverLockTime=30, ChangeoverTrialTime=30)
    assert _inputs(idf, ZONES[0]) == {'MixedModeCtrl': 1}
    # Written again, nothing changes; and the model is read with them
    given = _values(idf)
    mmc.set_mixed_mode_control_code(idf)
    assert _values(idf) == given
    _save(idf, tmp_path / 'modes.idf')
    again = load_idf(tmp_path / 'modes.idf')
    assert list(mmc.zones_with_control(again, 'rule')) == ZONES[:1]
    assert list(mmc.zones_with_control(again, 'trial_and_lock')) == ZONES[1:]

    # The modes the other way round: nothing is left of those of before
    modify_accis(idf, zone_arguments={ZONES[0]: TRIAL, ZONES[1]: RULE}, max_wind_speed=1000)
    _assert_mode(idf, ZONES[0], 'trial_and_lock', stock)
    _assert_mode(idf, ZONES[1], 'rule', stock)
    assert _inputs(idf, ZONES[0]) == TRIAL_INPUTS and _inputs(idf, ZONES[1]) == {'MixedModeCtrl': 1}
    # ... and with 'default', the programs and the objects of before
    modify_accis(idf, mixed_mode_control='default')
    assert not mmc.has_control(idf) and _programs(idf).keys() == stock.keys()
    for zone in ZONES:
        _assert_mode(idf, zone, 'default', stock)
        assert _inputs(idf, zone) == {}
    left, before = _values(idf), objects
    assert {key for key in left if left[key] != before.get(key)} <= {'ENERGYMANAGEMENTSYSTEM:PROGRAM',
                                                                    'ENERGYMANAGEMENTSYSTEM:GLOBALVARIABLE'}


@needs_idd
def test_the_option_of_the_hvac_system_is_of_the_default_mode(tmp_path):
    from accim.sim.accis import modify_accis

    # A zone with the option that gets another mode keeps its input, and the mode decides: with the rule, whose
    # program runs after that of the option; with the trial and lock, whose program does not look at the input
    idf = _model(tmp_path, script_type='vrf_mm')
    modify_accis(idf, hvac_mode=2, hvac_off_with_windows_open=True)
    with_option = _programs(idf)
    modify_accis(idf, zone_arguments={ZONES[0]: RULE, ZONES[1]: TRIAL})
    programs = _programs(idf)
    run = programs[f'RunACCIS_{ZONES[0]}']
    assert run.index(f'run ApplyHVACoff_{ZONES[0]}') < run.index(f'run ApplyWindowRule_{ZONES[0]}')
    assert programs[f'ApplyHVACoff_{ZONES[1]}'] == off.program_lines(ZONES[1], _windows(programs, ZONES[1]),
                                                                     trial_and_lock=True)
    assert all(_inputs(idf, zone)[off.INPUT] == 1 for zone in ZONES)
    # Taken away in them, the trial and lock keeps its program; back with 'default', they have the option
    modify_accis(idf, hvac_off_with_windows_open=False)
    assert f'ApplyHVACoff_{ZONES[1]}' in _programs(idf) and f'ApplyHVACoff_{ZONES[0]}' not in _programs(idf)
    modify_accis(idf, hvac_off_with_windows_open=True, mixed_mode_control='default')
    programs = _programs(idf)
    assert programs.keys() == with_option.keys()
    assert all(sorted(programs[name]) == sorted(lines) for name, lines in with_option.items())


@needs_idd
@pytest.mark.parametrize('mode', [RULE, TRIAL], ids=['rule', 'trial'])
def test_the_programs_that_are_not_those_of_accim_are_not_written_over(tmp_path, mode):
    from accim.sim.accis import modify_accis
    from accim.sim.ems.programs import set_program_lines

    idf = _model(tmp_path, script_type='vrf_mm')
    modify_accis(idf, hvac_mode=2)
    # A program of the second zone that is not that of accim: the call leaves the model as it was
    if mode is RULE:
        name, message = f'RunACCIS_{ZONES[1]}', f"zone '{ZONES[1]}' are not those of mixed mode"
        lines = [line for line in _programs(idf)[name] if not line.startswith('set ACST_')]
    else:
        window = _windows(_programs(idf), ZONES[1])[-1]
        name, message = f'SetWindowOperation_{window}', f'SetWindowOperation_{window} is not that of mixed mode'
        lines = _programs(idf)[name] + ['set Mine = 1']
    set_program_lines(idf.getobject('EnergyManagementSystem:Program', name), lines)
    before = _values(idf)
    with pytest.raises(ValueError, match=message):
        modify_accis(idf, **mode)
    assert _values(idf) == before
    if mode is RULE:
        # ... nor the models of accim 1.0.0, without the sensor of the design days that the program of the rule reads:
        # until the review of 2026-12-28 they got it, and EnergyPlus stopped
        sensor = idf.getobject('EnergyManagementSystem:Sensor', 'DesignDay')
        sensor.Name = 'Mine'
        with pytest.raises(ValueError, match=f"zone '{ZONES[0]}' are not those of mixed mode"):
            modify_accis(idf, zone_arguments={ZONES[0]: mode})
        sensor.Name = 'DesignDay'
        assert _values(idf) == before
    # The zone whose programs are those of accim can still get it
    modify_accis(idf, zone_arguments={ZONES[0]: mode})
    assert list(mmc.zones_with_control(idf, mode['mixed_mode_control'])) == ZONES[:1]
    assert _programs(idf)[name] == lines
    # A sensor of the model with the name of one of these that reads another output
    idf.getobject('EnergyManagementSystem:Sensor',
                  f'{ZONES[0]}_RadT').OutputVariable_or_OutputMeter_Name = 'Zone Air Relative Humidity'
    with pytest.raises(ValueError, match=f'EMS sensor {ZONES[0]}_RadT that reads another output'):
        mmc.check_control_code(idf, {ZONES[0]: mode['mixed_mode_control']})


@needs_idd
def test_the_modes_are_of_mixed_mode_and_of_the_zones_with_windows(tmp_path, monkeypatch):
    from accim.sim import accis
    from accim.sim.ems.programs import set_program_lines

    folders = [tmp_path / name for name in ('ac', 'mm')]
    for folder in folders:
        folder.mkdir()
    idf = _model(folders[0], script_type='vrf_ac')
    before = _values(idf)
    for mode in (RULE, TRIAL):
        with pytest.raises(ValueError, match='need a model in mixed mode'):
            accis.modify_accis(idf, **mode)
    assert _values(idf) == before
    accis.modify_accis(idf, mixed_mode_control='default')
    assert not mmc.has_control(idf)

    # A zone without windows that accim opens keeps its programs, with a warning
    idf = _model(folders[1], script_type='vrf_mm')
    accis.modify_accis(idf, hvac_mode=2)
    program = idf.getobject('EnergyManagementSystem:Program', f'RunACCIS_{ZONES[0]}')
    set_program_lines(program, [line for line in _programs(idf)[f'RunACCIS_{ZONES[0]}']
                                if not line.startswith('run SetWindowOperation_')])
    for mode in (RULE, TRIAL):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            accis.modify_accis(idf, zone_arguments={ZONES[0]: mode})
        assert any('no windows' in str(warning.message) for warning in caught), mode
        programs = _programs(idf)
        assert not any(name in programs for name in (f'ApplyWindowRule_{ZONES[0]}', f'ApplyHVACoff_{ZONES[0]}'))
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
    stock = _programs(idf)
    # Without the argument, the output IDF has none of its objects
    assert not any(text in str(_values(idf)) for text in ('MixedModeCtrl', 'Changeover', 'WindowRule', '_RadT'))
    for folder, given, modes in (
            ('rule', RULE, ('rule', 'rule')), ('trial', dict(TRIAL, changeover_lock_time=90), ('trial_and_lock',) * 2),
            ('each', dict(RULE, zone_arguments={'Block1:Zone2': dict(TRIAL, changeover_lock_time=90)}),
             ('rule', 'trial_and_lock')),
            ('one', dict(TRIAL, zone_arguments={'Block1:Zone1': {'mixed_mode_control': 'default'}},
                         changeover_lock_time=90), ('default', 'trial_and_lock'))):
        other_name, idf = run(folder, **given)
        assert other_name == name
        for zone, mode in zip(ZONES, modes):
            _assert_mode(idf, zone, mode, stock)
            assert _inputs(idf, zone) == {'default': {}, 'rule': {'MixedModeCtrl': 1},
                                          'trial_and_lock': dict(TRIAL_INPUTS, ChangeoverLockTime=90)}[mode]
        # Their outputs are requested at timestep frequency only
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
    for mode in (RULE, TRIAL, dict(zone_arguments={'Block1:Zone1': RULE})):
        with pytest.raises(ValueError, match="'rule' and 'trial_and_lock' need mixed mode .*not 'vrf_ac'"):
            AddAccis(**air_conditioned, **mode)
        with pytest.raises(ValueError, match="need(s)? setpoint_type 'temperature'"):
            AddAccis(**dict(ARGUMENTS, setpoint_type='pmv'), **mode)
    for given, message in ((dict(mixed_mode_control='x'), 'mixed_mode_control must be'),
                           (dict(changeover_temp_diff=2), "only mixed_mode_control='trial_and_lock' has"),
                           (dict(RULE, changeover_trial_time=5), "only mixed_mode_control='trial_and_lock' has"),
                           (dict(TRIAL, changeover_trial_tolerance=-1), 'changeover_trial_tolerance must be 0 or')):
        with pytest.raises(ValueError, match=message):
            AddAccis(**ARGUMENTS, **given)
    assert [path.name for path in folder.iterdir()] == ['model.idf']
    # In HVAC modes 0 and 1 they act in no timestep
    with pytest.warns(UserWarning, match=r'mixed_mode_control acts in HVAC mode 2 \(mixed mode\) only'):
        AddAccis(**dict(ARGUMENTS, hvac_mode=[0], ventilation_control=[0]), **RULE)


# The checks of verify_accim_simulation, against the programs ----------------------------------------------------------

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
def test_the_checks_expect_what_the_trial_and_lock_decides(existing_hvac, control, minimum_factor):
    # The programs run by the Erl interpreter for 5000 timesteps of 15 minutes of a zone that drifts, against the
    # opening factor and the lowering that the check expects from what they read, timestep by timestep
    from accim.utils.verification import _factor_if_open, _trial_and_lock_ventilates, _window_opening

    steps, volume = 5000, 250.0
    rng, operative, outdoor = _drift(steps, 20261227)
    radiant = operative + rng.uniform(-0.5, 1.5, steps)
    wind, occupants = rng.uniform(0, 10.6, steps), (rng.random(steps) < 0.95).astype(float)
    design_day = (rng.random(steps) < 0.01).astype(float)
    cooling = rng.choice([0.0, 0.0, 400.0, 2500.0, 9000.0], steps)
    heating = np.where(cooling > 0, 0.0, rng.choice([0.0, 0.0, 300.0], steps))
    erl = trial_tests._changeover(existing_hvac, opening_factor=True)
    found, lowered = np.empty(steps), np.empty(steps)
    for step in range(steps):
        outputs = trial_tests._timestep(
            erl, operative[step], outdoor[step], cooling=cooling[step], heating=heating[step], wind=wind[step],
            occupants=occupants[step], design_day=design_day[step], radiant=radiant[step], control=float(control),
            step=0.25, volume=volume, difference=1.5, lock=45.0, trial=30.0, tolerance=0.4, air_changes=12.0,
            minimum_factor=minimum_factor, narrowest_difference=1.0)
        found[step], lowered[step] = outputs[3], erl.get('ToVST_Z')
    values, calm = _read(operative, outdoor, wind=wind, occupants=occupants, design_day=design_day, radiant=radiant,
                         hvac_off=(cooling == 0) & (heating == 0), MultiplierVOF=minimum_factor)
    factor = _factor_if_open(control, values)
    state = dict(difference=1.5, lock=45.0, trial=30.0, tolerance=0.4, air_changes=12.0, cooled=cooling, volume=volume,
                 step=15.0, vent_ctrl=control, factor=factor)
    ventilates, checked, lowers = _trial_and_lock_ventilates(values, calm, state)
    assert checked.all()
    np.testing.assert_allclose(_window_opening(2, control, values, (ventilates, checked)), found, atol=1e-12)
    np.testing.assert_array_equal(lowers, lowered)
    assert (found > 0).sum() > 150 and lowered.sum() > 50 and ((found > 0) & (cooling > 0)).sum() > 5
    # The state of the first timesteps of an environment is that which its warm-up days left, which the outputs do
    # not have: those timesteps are not checked until it cannot matter, and from then on the check expects what the
    # programs do
    unchecked = []
    for first in range(1, steps - 600, 97):
        last = first + 600
        period = {name: (value[first:last].copy() if isinstance(value, np.ndarray) else value)
                  for name, value in values.items()}
        period['operative'][0] = np.nan
        for given in ({'found': found[first:last]}, {}):
            own = dict(state, cooled=cooling[first:last], factor=factor[first:last], **given)
            ventilates, known, lowers = _trial_and_lock_ventilates(period, calm[first:last], own)
            expected = _window_opening(2, control, period, (ventilates, known))
            compared = np.isfinite(expected)
            assert not known[:4].any(), first
            np.testing.assert_allclose(expected[compared], found[first:last][compared], atol=1e-12, err_msg=str(first))
            np.testing.assert_array_equal(lowers[known], lowered[first:last][known], err_msg=str(first))
            unchecked.append(int((~compared).sum()))
    assert len(unchecked) > 80 and np.median(unchecked) < 100


def test_the_state_that_the_warm_up_days_of_a_trial_leave():
    # The programs begin the run period in a trial with the windows open, fail and set a lock in its second timestep:
    # a check that began without a state would try changeovers of its own while the programs are locked. The timesteps
    # are not checked until seven in a row (the lock of six, and one more) in which no changeover could be tried and no
    # lock could be set
    from accim.utils.verification import _trial_and_lock_ventilates

    erl = trial_tests._changeover()
    assert trial_tests._timestep(erl, 25.0, 20.0, cooling=800.0, control=0.0)[3] == 1.0   # the last of the warm-up
    rows = ([(25.2, 20.0, 0.0), (25.6, 20.0, 0.0)]              # open in the trial; then it fails: the lock
            + [(25.0, 20.0, 800.0)] * 5                         # the programs are locked
            + [(25.0, 20.0, 800.0)] * 2                         # the changeover after the lock
            + [(27.0, 30.0, 0.0)] * 9                           # a warmer outdoor air: closed, and nothing to try
            + [(25.0, 20.0, 800.0), (25.6, 20.0, 0.0)] + [(25.0, 20.0, 800.0)] * 7)
    found = np.array([trial_tests._timestep(erl, *row[:2], cooling=row[2], control=0.0)[3] for row in rows])
    operative, outdoor, cooled = (np.array(column, dtype=float) for column in zip(*rows))
    assert found.tolist() == [1, 0, 0, 0, 0, 0, 0, 1, 1] + [0] * 9 + [1, 0, 0, 0, 0, 0, 0, 1, 1]
    count = len(rows)
    values, calm = _read(operative, outdoor, wind=np.full(count, 3.0), occupants=np.full(count, 2.0),
                         radiant=np.full(count, 27.0), design_day=np.zeros(count), hvac_off=cooled == 0,
                         MultiplierVOF=0.25)
    values['operative'][0] = np.nan
    for given in ({'found': found}, {}):
        ventilates, checked, _ = _trial_and_lock_ventilates(values, calm, dict(
            difference=2.0, lock=60.0, trial=20.0, tolerance=0.5, air_changes=0.0, cooled=cooled, volume=300.0,
            step=10.0, vent_ctrl=0, factor=np.ones(count), **given))
        assert not checked[:9].any() and checked[17:].all()
        np.testing.assert_array_equal(ventilates[checked], found[checked] > 0)


@pytest.mark.parametrize('existing_hvac', [False, True])
@pytest.mark.parametrize('control, minimum_factor', [(0, 0.25), (2, 0.25), (2, 0.0)])
def test_the_checks_expect_what_the_rule_decides(existing_hvac, control, minimum_factor):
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
    control_values = dict(cooled=cooling, heated=heating, found=found, factor=factor)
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
    # (EnergyPlus 25.1): what the author asked for. With the rule and with the trial and lock the windows take over
    # from the coils, which have no load in any timestep with them open, they save cooling, and the zones do not go
    # above their cooling setpoint with them open but by 0.07 K in one timestep, after which they close; with 'default'
    # the windows never follow the cooling
    from accim.sim.accis import load_idf, modify_accis

    from .test_hvac_off import _run

    rules = _study()
    model = _model(tmp_path, script_type='vrf_mm')
    run_period = model.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 2, 20
    run_period.End_Month, run_period.End_Day_of_Month = 2, 22
    modify_accis(model, min_outdoor_temp_offset=50, max_wind_speed=50)
    rules.add_timestep_outputs(model)
    zones = rules.mixed_mode_zones(model)
    _save(model, tmp_path / 'base.idf')
    for name in mmc.CONTROLS:
        model = load_idf(tmp_path / 'base.idf')
        if name != 'default':
            modify_accis(model, mixed_mode_control=name)
        _save(model, tmp_path / f'{name}.idf')
    _run(tmp_path, list(mmc.CONTROLS))
    rows = {name: rules.indicators(tmp_path / name / 'run.csv', zones, 6) for name in mmc.CONTROLS}
    assert rows['rule']['Windows open (h)'] > rows['default']['Windows open (h)'] + 2
    for name in ('rule', 'trial_and_lock'):
        assert rows[name]['Windows open and cooling (h)'] == rows[name]['Windows open and heating (h)'] == 0
        # (the trial and lock lowers the zones to their ventilation setpoint: in three days it can use more)
        if name == 'rule':
            assert rows[name]['Cooling coils (kWh)'] < 0.95 * rows['default']['Cooling coils (kWh)']
        frame = pd.read_csv(tmp_path / name / 'run.csv')
        frame.columns = [column.strip() for column in frame.columns]
        changes = 0
        for zone, key in zip(ZONES, ('BLOCK1:ZONE1', 'BLOCK1:ZONE2')):
            own = _zone_frame(frame, zone, key)
            before = own.shift(1)
            taken = own.opened & ~before.opened.fillna(True).astype(bool) & (before.cooling > 0)
            changes += int(taken.sum())
            open_and_occupied = own.opened & (own.occupants > 0)
            assert (own.operative - own.high)[open_and_occupied].max() < 0.1, (name, zone)
            if name == 'trial_and_lock':
                # The changeover is at the ventilation setpoint: the coil lowered the zone to it
                assert ((before.operative - own.middle)[taken]).max() <= ch.AT_THE_SETPOINT + 0.01, zone
        assert changes >= 4, name


@needs_energyplus
def test_the_modes_with_the_existing_hvac_systems_in_energyplus(tmp_path):
    # The sample model with PTACs ('ex_mm'), the rule in a zone and the trial and lock in the other, HVAC mode 2 and
    # ventilation control 2, 20 to 22 February in Seville: neither PTAC cools nor heats with the windows open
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
    stock = _programs(model)
    for name in ('Cooling Coil Total Cooling Rate', 'Heating Coil Heating Rate',
                 'AFN Surface Venting Window or Door Opening Factor'):
        model.newidfobject('Output:Variable', Key_Value='*', Variable_Name=name, Reporting_Frequency='Timestep')
    modify_accis(model, zone_arguments={ZONES[0]: RULE, ZONES[1]: TRIAL})
    for zone, mode in zip(ZONES, ('rule', 'trial_and_lock')):
        _assert_mode(model, zone, mode, stock, existing_hvac=True)
    _save(model, tmp_path / 'modes.idf')
    _run(tmp_path, ['modes'], processes=1)
    frame = pd.read_csv(tmp_path / 'modes' / 'run.csv')
    frame.columns = [column.strip() for column in frame.columns]
    for key in ('BLOCK1:ZONE1', 'BLOCK1:ZONE2'):
        opened, loaded = _coils(frame, (f'{key}_WALL', 'OPENING FACTOR'), ((f'{key} ', 'COIL', 'RATE'),))
        assert opened.sum() > 6 and loaded.sum() > 20 and not (opened & loaded).any(), key


@needs_energyplus
def test_the_verification_of_a_simulation_with_the_modes(tmp_path, capsys):
    # A simulation of three days with the rule in a zone and the trial and lock in the other, HVAC mode 2 and
    # ventilation control 2, the detailed outputs at timestep frequency: verify_accim_simulation expects the opening
    # factor of every window, the decision of each zone and its thermostat, in every timestep that it checks
    from accim.utils.verification import verify_accim_simulation

    from .test_verification import _add_accis, _energyplus, _run_energyplus, _window_surfaces

    building = _add_accis(tmp_path, 'timestep', {'Block1:Zone1': RULE, 'Block1:Zone2': TRIAL}, script_type='vrf_mm',
                          output_type='detailed', comfort_standard=[1], category=[2], comfort_mode=[3], hvac_mode=[2],
                          ventilation_control=[2])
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
        mode = 'rule' if surface.upper().split('_WALL')[0].endswith('ZONE1') else 'trial_and_lock'
        assert f"with mixed_mode_control='{mode}' in its zone" in line
        assert checked > 200 and opened > 6, line
    for zone, check in zip(ZONES, ('Check2_WindowDecision', 'Check2_LoweredToVST')):
        [line] = [line for line in output.splitlines() if line.startswith(f"  '{zone}' {check}")]
        assert int(re.search(r': 0 mismatch\(es\) in (\d+) timesteps', line).group(1)) > 200, line
    # The coils are off with the windows open in both zones, although neither has the option of 'default'
    assert all(any(f"'{zone}' Check2_CoilsOff" in line and ': 0 mismatch(es)' in line for line in output.splitlines())
               for zone in ZONES), output


@needs_energyplus
def test_check_2_says_which_windows_it_could_not_check(tmp_path, capsys):
    # A lock longer than the run (three days, in a run of one): the state that the warm-up days leave may matter in
    # every timestep, so check 2 has no timestep of the windows of that zone to compare, and says so
    from accim.utils.verification import AccimSimulationVerifier, verify_accim_simulation

    from .test_verification import _add_accis, _energyplus, _run_energyplus, _window_surfaces

    building = _add_accis(tmp_path, 'timestep', {'Block1:Zone1': dict(TRIAL, changeover_lock_time=3 * 24 * 60)},
                          script_type='vrf_mm', output_type='detailed', comfort_standard=[1], category=[2],
                          comfort_mode=[3], hvac_mode=[2], ventilation_control=[2])
    surfaces = _window_surfaces(building)
    eso, model = _run_energyplus(tmp_path, building, (7, 6), (7, 6))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        result = verify_accim_simulation(str(eso), str(model), eplus_install_dir=str(_energyplus()))
    output = capsys.readouterr().out
    assert result.empty and result.attrs['compared'] and len(surfaces) == 6
    unchecked = [line for line in result.attrs['not_checked'] if "with mixed_mode_control='trial_and_lock'" in line]
    assert len(unchecked) == 3 and not re.search(r'Check2_OpeningFactor.* in 0 timesteps', output)
    for window, surface in surfaces.items():
        lines = [line for line in output.splitlines() if line.startswith(f"  '{window}'")]
        if surface.upper().split('_WALL')[0].endswith('ZONE1'):
            assert [line.strip() for line in lines] == [line for line in unchecked if line.startswith(f"'{window}'")]
        else:
            # The windows of the other zone, with 'default', are checked in every timestep but the first one
            assert any(' Check2_OpeningFactor' in line and ': 0 mismatch(es) in 143 timesteps' in line
                       for line in lines)
    # AccimSimulationVerifier, which has the same check, does not end its summary as if the windows had passed
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        verifier = AccimSimulationVerifier(str(eso), str(model), eplus_install_dir=str(_energyplus()))
    capsys.readouterr()
    assert verifier.violations['window'].empty and '0 mismatch(es)' in verifier.summary.splitlines()[-1]
    assert 'line(s) above say what was not' in verifier.summary.splitlines()[-1]
