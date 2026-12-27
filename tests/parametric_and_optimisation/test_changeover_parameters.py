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
