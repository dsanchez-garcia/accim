"""Tests for the parameters of the changeover from the cooling to the windows of mixed mode of the parametric module
(:mod:`accim.sim.ems.changeover`, 2026-12-23): ``changeover_temp_diff``, ``changeover_lock_time``,
``changeover_trial_time``, ``changeover_trial_tolerance`` and ``changeover_max_air_changes``, with the accim predefined
models, the accim custom models and the setpoints of the hooks. tests/core/test_changeover.py checks the changeover."""
import shutil
import warnings
from pathlib import Path

import pytest

from accim.parametric_and_optimisation import parameters, params_dicts
from accim.parametric_and_optimisation.funcs_for_besos import param_accis
from accim.parametric_and_optimisation.main import ParametricSimulation
from accim.sim.ems import changeover as ch

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
NAMES = {'changeover_temp_diff': param_accis.modify_ChangeoverTempDiff,
         'changeover_lock_time': param_accis.modify_ChangeoverLockTime,
         'changeover_trial_time': param_accis.modify_ChangeoverTrialTime,
         'changeover_trial_tolerance': param_accis.modify_ChangeoverTrialTol,
         'changeover_max_air_changes': param_accis.modify_ChangeoverMaxACH}
CLASSES = {'changeover_temp_diff': parameters.ChangeoverTempDiff,
           'changeover_lock_time': parameters.ChangeoverLockTime,
           'changeover_trial_time': parameters.ChangeoverTrialTime,
           'changeover_trial_tolerance': parameters.ChangeoverTrialTolerance,
           'changeover_max_air_changes': parameters.ChangeoverMaxAirChanges}


def _simulation(parameters_type):
    return ParametricSimulation(buildings=None, epws=['Test.epw'], parameters_type=parameters_type,
                                bypass_add_accis=True)


def test_the_parameters_of_the_changeover():
    assert tuple(NAMES) == ch.ARGUMENTS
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

    return {zone: {name: value for name, value in read_inputs(program).items() if name in ch.INPUTS}
            for zone, program in input_programs(idf).items()}


def _programs(idf):
    return {str(program.Name): [str(line).strip() for line in program.fieldvalues[2:]]
            for program in idf.idfobjects['EnergyManagementSystem:Program']}


@pytest.mark.skipif(not SAMPLE_IDF.exists(), reason='needs the sample IDF of the repository')
def test_the_modifiers_of_the_changeover(tmp_path):
    idf = _model(tmp_path)
    stock = _programs(idf)
    # The arguments before changeover_temp_diff wait in the inputs, and the programs do not change
    param_accis.modify_ChangeoverLockTime(idf, 30)
    assert all(values == {'ChangeoverLockTime': 30} for values in _inputs(idf).values())
    assert not ch.has_changeover(idf)
    assert all(lines == stock[name] for name, lines in _programs(idf).items() if not name.startswith('SetInputData_'))
    # changeover_temp_diff: the changeover, with the lock given before and the defaults of the others
    param_accis.modify_ChangeoverTempDiff(idf, 1.5)
    for zone, values in _inputs(idf).items():
        assert values == dict(ChangeoverTempDiff=1.5, ChangeoverLockTime=30, ChangeoverTrialTime=20,
                              ChangeoverTrialTol=0.5, ChangeoverMaxACH=0)
        assert _programs(idf)[f'ApplyAST_{zone}'] == ch.zone_program_lines(zone)
    assert ch.has_changeover(idf) and ch.INIT_PROGRAM in _programs(idf)
    for modifier, name, value in ((param_accis.modify_ChangeoverTrialTime, 'ChangeoverTrialTime', 10),
                                  (param_accis.modify_ChangeoverTrialTol, 'ChangeoverTrialTol', 0.3),
                                  (param_accis.modify_ChangeoverMaxACH, 'ChangeoverMaxACH', 10),
                                  (param_accis.modify_ChangeoverTempDiff, 'ChangeoverTempDiff', 3)):
        modifier(idf, value)
        assert all(values[name] == value for values in _inputs(idf).values())
    # The wrapper classes call them
    CLASSES['changeover_lock_time']().modify(idf, 90)
    assert all(values['ChangeoverLockTime'] == 90 for values in _inputs(idf).values())
    for modifier, message in ((param_accis.modify_ChangeoverTempDiff, 'changeover_temp_diff must be 0 or more'),
                              (param_accis.modify_ChangeoverLockTime, 'changeover_lock_time must be 0 or more')):
        with pytest.raises(ValueError, match=message):
            modifier(idf, -1)

    # It is of mixed mode
    (tmp_path / 'other').mkdir()
    with pytest.raises(ValueError, match='needs a model in mixed mode'):
        param_accis.modify_ChangeoverTempDiff(_model(tmp_path / 'other', script_type='vrf_ac'), 2)
    # A model whose programs of mixed mode are not those of accim is left as it was, without the input
    from accim.sim.ems.programs import set_program_lines

    (tmp_path / 'mine').mkdir()
    idf = _model(tmp_path / 'mine')
    zone = sorted(_inputs(idf))[-1]
    program = idf.getobject('EnergyManagementSystem:Program', f'ApplyAST_{zone}')
    set_program_lines(program, _programs(idf)[f'ApplyAST_{zone}'] + ['set Mine = 1'])
    before = _programs(idf)
    with pytest.raises(ValueError, match=f'ApplyAST_{zone} is not that of mixed mode of this version of accim'):
        param_accis.modify_ChangeoverTempDiff(idf, 2)
    assert _programs(idf) == before and not ch.has_changeover(idf)
