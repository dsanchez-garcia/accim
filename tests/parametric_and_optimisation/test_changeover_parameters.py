"""Tests for the parameters of the modes of mixed mode of the parametric module: ``mixed_mode_control``
(:mod:`accim.sim.ems.mixed_mode_control`, 2026-12-27) and those of its trial and lock
(:mod:`accim.sim.ems.changeover`, 2026-12-23), ``changeover_temp_diff``, ``changeover_lock_time``,
``changeover_trial_time``, ``changeover_trial_tolerance`` and ``changeover_max_air_changes``, with the accim predefined
models, the accim custom models and the setpoints of the hooks. tests/core/test_mixed_mode_control.py checks the
modes."""
import shutil
import warnings
from pathlib import Path

import pytest

from accim.parametric_and_optimisation import parameters, params_dicts
from accim.parametric_and_optimisation.funcs_for_besos import param_accis
from accim.parametric_and_optimisation.main import ParametricSimulation
from accim.sim.ems import changeover as ch
from accim.sim.ems import mixed_mode_control as mmc
from accim.sim.ems import window_rule as wr

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
NAMES = {'mixed_mode_control': param_accis.modify_MixedModeCtrl,
         'changeover_temp_diff': param_accis.modify_ChangeoverTempDiff,
         'changeover_lock_time': param_accis.modify_ChangeoverLockTime,
         'changeover_trial_time': param_accis.modify_ChangeoverTrialTime,
         'changeover_trial_tolerance': param_accis.modify_ChangeoverTrialTol,
         'changeover_max_air_changes': param_accis.modify_ChangeoverMaxACH}
CLASSES = {'mixed_mode_control': parameters.MixedModeControl,
           'changeover_temp_diff': parameters.ChangeoverTempDiff,
           'changeover_lock_time': parameters.ChangeoverLockTime,
           'changeover_trial_time': parameters.ChangeoverTrialTime,
           'changeover_trial_tolerance': parameters.ChangeoverTrialTolerance,
           'changeover_max_air_changes': parameters.ChangeoverMaxAirChanges}


def _simulation(parameters_type):
    return ParametricSimulation(buildings=None, epws=['Test.epw'], parameters_type=parameters_type,
                                bypass_add_accis=True)


def test_the_parameters_of_the_modes():
    assert tuple(NAMES) == (mmc.ARGUMENT, *ch.ARGUMENTS)
    for name, modifier in NAMES.items():
        assert params_dicts.accim_predef_model_params[name] is modifier
        assert params_dicts.accim_custom_model_params[name] is modifier
        assert params_dicts.hook_accis_params[name] is modifier
        assert params_dicts.all_params[name] is modifier
        assert CLASSES[name]().name == name
        assert name in parameters.get_available_params_accim_predef_models()
        assert name in parameters.get_available_params_accim_custom_models()
    for parameters_type in ('accim predefined model', 'accim custom model'):
        assert set(NAMES) <= set(_simulation(parameters_type).get_available_parameters())
    # Not with the PMV-based setpoints, whose mixed mode (accim.sim.pmv_mixed_mode) has its own parameters of the
    # changeover: pmv_changeover_temp_diff...
    for parameters_type in ('apmv setpoints', 'epmv setpoints'):
        assert not set(NAMES) & set(_simulation(parameters_type).get_available_parameters())
    descriptor = parameters.accis_parameter('changeover_temp_diff', (0.5, 3.0)).value_descriptors[0]
    assert descriptor.name == 'changeover_temp_diff'


def _model(tmp_path, script_type='vrf_mm'):
    from accim.sim.accis import add_accis_to_idf, load_idf

    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    idf = load_idf(tmp_path / 'model.idf')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(idf, script_type=script_type, supply_air_temp_input_method='temperature difference',
                         output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                         setpoint_type='temperature', verbose=False)
    return idf


def _inputs(idf):
    from accim.sim.ems.inputs import input_programs, read_inputs

    return {zone: {name: value for name, value in read_inputs(program).items() if name in (mmc.INPUT, *ch.INPUTS)}
            for zone, program in input_programs(idf).items()}


def _programs(idf):
    return {str(program.Name): [str(line).strip() for line in program.fieldvalues[2:]]
            for program in idf.idfobjects['EnergyManagementSystem:Program']}


def test_the_parameters_of_the_trial_and_lock_need_that_mode():
    # The parameters changeover_... do nothing without mixed_mode_control 2 (the trial and lock) among its options, or
    # in its range: a study with them alone is an error when its parameters are set
    message = r"The parameters \['changeover_lock_time'\] are of mixed_mode_control 2"
    for given in ([0, 1], [1], (0, 1)):
        with pytest.raises(ValueError, match=message):
            mmc.check_parameters([], {'mixed_mode_control': given, 'changeover_lock_time': [30, 60]})
    for given in ([0, 1, 2], [2], [2.0], (0, 2)):
        mmc.check_parameters([], {'mixed_mode_control': given, 'changeover_lock_time': [30, 60]})
    # Without the parameter of the mode, that of the zones of the models (which a study without models has not)
    mmc.check_parameters([], {'changeover_lock_time': [30, 60]})
    mmc.check_parameters([None], {'changeover_lock_time': [30, 60]})
    mmc.check_parameters([], {'mixed_mode_control': [0, 1]})
    simulation = _simulation('accim predefined model')
    with pytest.raises(ValueError, match=message):
        simulation.set_parameters(accis_params_dict={'mixed_mode_control': [0, 1], 'changeover_lock_time': [30, 60]})
    simulation.set_parameters(accis_params_dict={'changeover_lock_time': [30, 60], 'mixed_mode_control': [0, 1, 2]})
    assert len(simulation.parameters_list) == 2


@pytest.mark.skipif(not SAMPLE_IDF.exists(), reason='needs the sample IDF of the repository')
def test_the_modifier_of_the_ventilation_control_writes_the_automatic_opening(tmp_path):
    # ventilation_control 4 (accim.sim.ems.auto_opening, 2026-12-28) has programs of its own: a study writes them, and
    # takes them away with another ventilation control
    from accim.sim.ems import auto_opening as ao

    assert params_dicts.accim_predef_model_params['ventilation_control'] is param_accis.modify_VentCtrl
    idf = _model(tmp_path)
    param_accis.modify_HVACmode(idf, 2)
    param_accis.modify_VentCtrl(idf, 2)
    stock, zones = _programs(idf), sorted(_inputs(idf))
    outputs = {str(output.Name) for output in idf.idfobjects['EnergyManagementSystem:OutputVariable']}
    # In both orders with the rule, which needs its own programs with it
    for modifiers in ((param_accis.modify_VentCtrl, 4), (param_accis.modify_MixedModeCtrl, 1)), (
            (param_accis.modify_MixedModeCtrl, 1), (param_accis.modify_VentCtrl, 4)):
        for modifier, value in modifiers:
            modifier(idf, value)
        for zone in zones:
            programs = _programs(idf)
            windows = [line.split('_', 1)[1] for line in programs[f'RunACCIS_{zone}']
                       if line.startswith('run SetWindowOperation_')]
            assert programs[f'SetAutoOpening_{zone}'] == ao.opening_program_lines(zone)
            assert programs[f'ApplyWindowRule_{zone}'] == wr.automatic_rule_program_lines(zone, windows)
        # 'default' has the program that applies it with its conditions; and another control, those of always
        param_accis.modify_MixedModeCtrl(idf, 0)
        assert all(f'ApplyAutoOpening_{zone}' in _programs(idf) and f'ApplyWindowRule_{zone}' not in _programs(idf)
                   for zone in zones)
        param_accis.modify_VentCtrl(idf, 2)
        assert _programs(idf) == stock and not ao.has_automatic_opening(idf)
        assert {str(output.Name) for output in idf.idfobjects['EnergyManagementSystem:OutputVariable']} == outputs

    # Not with the trial and lock, whichever comes first: nothing changes
    param_accis.modify_MixedModeCtrl(idf, 2)
    before = _programs(idf)
    with pytest.raises(ValueError, match="ventilation_control 4 .* needs mixed_mode_control 'default' or 'rule'"):
        param_accis.modify_VentCtrl(idf, 4)
    assert _programs(idf) == before
    with pytest.raises(ValueError, match="parameter 'ventilation_control' has 4 among its options, and a model of the "
                                         "study has zones with mixed_mode_control 'trial_and_lock'"):
        mmc.check_parameters([idf], {'ventilation_control': [0, 4]})
    # (the parameter that comes before takes that mode from the zones, unless it gives it too: its combinations with it
    # are left out of the plan)
    mmc.check_parameters([idf], {'mixed_mode_control': [0, 1], 'ventilation_control': [0, 4]})
    mmc.check_parameters([idf], {'ventilation_control': [0, 2]})
    param_accis.modify_MixedModeCtrl(idf, 0)
    mmc.check_parameters([idf], {'ventilation_control': [0, 4], 'mixed_mode_control': [0, 1, 2]})
    param_accis.modify_VentCtrl(idf, 4)
    before = _programs(idf)
    with pytest.raises(ValueError, match="ventilation_control 4 .* needs mixed_mode_control 'default' or 'rule'"):
        param_accis.modify_MixedModeCtrl(idf, 2)
    assert _programs(idf) == before
    with pytest.raises(ValueError, match="parameter 'mixed_mode_control' has 2 among its options, and a model of the "
                                         'study has zones with ventilation_control 4'):
        mmc.check_parameters([idf], {'mixed_mode_control': (0, 2)})
    mmc.check_parameters([idf], {'mixed_mode_control': [0, 1]})
    mmc.check_parameters([idf], {'ventilation_control': [0, 2], 'mixed_mode_control': [0, 1, 2]})

    # Natural ventilation has the ventilation controls 0 and 1 only: a study with one of the two parameters looks at
    # the other in its models (with both, those combinations are left out of the plan)
    with pytest.raises(ValueError, match="parameter 'hvac_mode' has 1 among its options, and the zone 'Block1_Zone.' "
                                         'of a model of the study has ventilation_control 4'):
        mmc.check_parameters([None, idf], {'hvac_mode': [1, 2]})
    mmc.check_parameters([idf], {'hvac_mode': [0, 2]})
    mmc.check_parameters([idf], {'hvac_mode': [1, 2], 'ventilation_control': [0, 4]})
    mmc.check_parameters([idf], {'ventilation_control': [0, 4]})
    param_accis.modify_VentCtrl(idf, 1)
    mmc.check_parameters([idf], {'hvac_mode': [0, 1, 2]})
    param_accis.modify_HVACmode(idf, 1)
    with pytest.raises(ValueError, match="parameter 'ventilation_control' has 2 among its options, and the zone "
                                         "'Block1_Zone.' of a model of the study has hvac_mode 1"):
        mmc.check_parameters([idf], {'ventilation_control': [0, 2, 4]})
    mmc.check_parameters([idf], {'ventilation_control': [0, 1]})

    # In full air-conditioning it is an input that no program reads, as with the other values
    (tmp_path / 'other').mkdir()
    other = _model(tmp_path / 'other', script_type='vrf_ac')
    names = set(_programs(other))
    for value in (2, 4):
        param_accis.modify_VentCtrl(other, value)
        assert set(_programs(other)) == names and not ao.has_automatic_opening(other)
        assert all(f'set VentCtrl = {value}' in lines for name, lines in _programs(other).items()
                   if name.startswith('SetInputData_'))
        mmc.check_parameters([other], {'hvac_mode': [1]})


@pytest.mark.skipif(not SAMPLE_IDF.exists(), reason='needs the sample IDF of the repository')
def test_the_modifiers_of_the_modes(tmp_path):
    idf = _model(tmp_path)
    stock = _programs(idf)
    with pytest.raises(ValueError, match='are of mixed_mode_control 2'):
        mmc.check_parameters([idf], {'changeover_lock_time': [30, 60]})
    # The arguments before mixed_mode_control wait in the inputs, and the programs do not change
    param_accis.modify_ChangeoverLockTime(idf, 30)
    assert all(values == {'ChangeoverLockTime': 30} for values in _inputs(idf).values())
    assert not mmc.has_control(idf)
    assert all(lines == stock[name] for name, lines in _programs(idf).items() if not name.startswith('SetInputData_'))
    # The trial and lock, with the lock given before and the defaults of the others
    param_accis.modify_MixedModeCtrl(idf, 2)
    expected = dict(MixedModeCtrl=2, ChangeoverTempDiff=2, ChangeoverLockTime=30, ChangeoverTrialTime=20,
                    ChangeoverTrialTol=0.5, ChangeoverMaxACH=0)
    assert _inputs(idf) == dict.fromkeys(_inputs(idf), expected)
    assert all(_programs(idf)[f'ApplyAST_{zone}'] == ch.zone_program_lines(zone) for zone in _inputs(idf))
    assert ch.INIT_PROGRAM in _programs(idf)
    mmc.check_parameters([idf], {'changeover_lock_time': [30, 60]})
    for name, value in (('changeover_temp_diff', 1.5), ('changeover_trial_time', 10),
                        ('changeover_trial_tolerance', 0.3), ('changeover_max_air_changes', 10)):
        NAMES[name](idf, value)
        assert all(values[ch.INPUTS[ch.ARGUMENTS.index(name)]] == value for values in _inputs(idf).values())
        with pytest.raises(ValueError, match=f'{name} must be 0 or more'):
            NAMES[name](idf, -1)
    # The wrapper classes call them
    CLASSES['changeover_lock_time']().modify(idf, 90)
    assert all(values['ChangeoverLockTime'] == 90 for values in _inputs(idf).values())
    # The rule, by its number or its name; and 0 gives the programs of always back
    for value in (1, 1.0, 'rule'):
        CLASSES['mixed_mode_control']().modify(idf, value)
        assert _inputs(idf) == dict.fromkeys(_inputs(idf), {'MixedModeCtrl': 1})
        assert wr.INIT_PROGRAM in _programs(idf) and ch.INIT_PROGRAM not in _programs(idf)
    param_accis.modify_MixedModeCtrl(idf, 0)
    assert _programs(idf) == stock and not mmc.has_control(idf)
    for value in (3, None, True, 'windows'):
        with pytest.raises(ValueError, match='mixed_mode_control must be'):
            param_accis.modify_MixedModeCtrl(idf, value)

    # They are of mixed mode
    (tmp_path / 'other').mkdir()
    other = _model(tmp_path / 'other', script_type='vrf_ac')
    for modifier in (param_accis.modify_MixedModeCtrl, param_accis.modify_ChangeoverTempDiff):
        with pytest.raises(ValueError, match='needs a model in mixed mode'):
            modifier(other, 2)
    # A model whose programs of mixed mode are not those of accim is left as it was, without the input
    from accim.sim.ems.programs import set_program_lines

    zone = sorted(_inputs(idf))[-1]
    program = idf.getobject('EnergyManagementSystem:Program', f'ApplyAST_{zone}')
    set_program_lines(program, _programs(idf)[f'ApplyAST_{zone}'] + ['set Mine = 1'])
    before = _programs(idf)
    with pytest.raises(ValueError, match=f'ApplyAST_{zone} is not that of mixed mode of this version of accim'):
        param_accis.modify_MixedModeCtrl(idf, 2)
    assert _programs(idf) == before and not mmc.has_control(idf)
