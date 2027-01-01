"""Tests for the parameter ``hvac_off_with_windows_open`` of the parametric module (:mod:`accim.sim.ems.hvac_off`,
2026-12-24): neither heating nor cooling while the windows of a zone are open in mixed mode, with the accim predefined
models, the accim custom models and the setpoints of the hooks. tests/core/test_hvac_off.py checks the option."""
import inspect
import shutil
import warnings
from pathlib import Path

import pytest

from accim.parametric_and_optimisation import parameters, params_dicts
from accim.parametric_and_optimisation.funcs_for_besos import param_accis
from accim.parametric_and_optimisation.main import ParametricSimulation
from accim.sim.ems import hvac_off as ho

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
NAME = 'hvac_off_with_windows_open'


def _simulation(parameters_type):
    return ParametricSimulation(buildings=None, epws=['Test.epw'], parameters_type=parameters_type,
                                bypass_add_accis=True)


def test_the_parameter_of_the_option():
    assert ho.ARGUMENT == NAME
    for parameters_of_a_type in (params_dicts.accim_predef_model_params, params_dicts.accim_custom_model_params,
                                 params_dicts.hook_accis_params, params_dicts.all_params):
        assert parameters_of_a_type[NAME] is param_accis.modify_HVACoffVent
    assert parameters.HVACOffWithWindowsOpen().name == NAME
    assert NAME in parameters.get_available_params_accim_predef_models()
    assert NAME in parameters.get_available_params_accim_custom_models()
    for parameters_type in ('accim predefined model', 'accim custom model'):
        assert NAME in _simulation(parameters_type).get_available_parameters()
    # Not with the PMV-based setpoints, in whose mixed mode (accim.sim.pmv_mixed_mode, with its own parameters:
    # pmv_mixed_mode...) the HVAC system is always off while the windows are open
    for parameters_type in ('apmv setpoints', 'epmv setpoints'):
        assert NAME not in _simulation(parameters_type).get_available_parameters()
    # Its two values are those of a categorical parameter
    descriptor = parameters.accis_parameter(NAME, [0, 1]).value_descriptors[0]
    assert descriptor.name == NAME and list(descriptor.options) == [0, 1]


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

    return {zone: read_inputs(program).get(ho.INPUT) for zone, program in input_programs(idf).items()}


def _programs(idf):
    """Return the lines of the programs, those of the inputs of the zones in alphabetical order (the option is written
    after the inputs that they have when it is given)."""
    programs = {str(program.Name): [str(line).strip() for line in program.fieldvalues[2:]]
                for program in idf.idfobjects['EnergyManagementSystem:Program']}
    return {name: sorted(lines) if name.startswith('SetInputData_') else lines for name, lines in programs.items()}


@pytest.mark.skipif(not SAMPLE_IDF.exists(), reason='needs the sample IDF of the repository')
def test_the_modifier_of_the_option(tmp_path):
    idf = _model(tmp_path)
    stock = _programs(idf)
    param_accis.modify_HVACoffVent(idf, 1)
    given = _programs(idf)
    assert ho.has_hvac_off(idf) and set(_inputs(idf).values()) == {1}
    for zone in _inputs(idf):
        assert f'run {ho.PROGRAM_PREFIX}{zone}' in given[f'RunACCIS_{zone}']
        assert given[f'{ho.PROGRAM_PREFIX}{zone}'][0] == 'if (HVACoffVent == 1) && (HVACmode == 2)'
    # 0 takes it away: the programs are those of the model without it
    param_accis.modify_HVACoffVent(idf, 0)
    assert _programs(idf) == stock and not ho.has_hvac_off(idf) and set(_inputs(idf).values()) == {None}
    # The wrapper class calls it, and its input stays with another mode, given before or after it
    parameters.HVACOffWithWindowsOpen().modify(idf, True)
    param_accis.modify_MixedModeCtrl(idf, 1)
    both = _programs(idf)
    assert set(_inputs(idf).values()) == {1}
    param_accis.modify_HVACoffVent(idf, False)
    param_accis.modify_HVACoffVent(idf, 1)
    assert _programs(idf) == both
    for value in (2, 'yes', None):
        with pytest.raises(ValueError, match=f'{NAME} must be True or False'):
            param_accis.modify_HVACoffVent(idf, value)
    assert _programs(idf) == both

    # It is of mixed mode
    (tmp_path / 'other').mkdir()
    idf = _model(tmp_path / 'other', script_type='vrf_ac')
    with pytest.raises(ValueError, match=f'{NAME} needs a model in mixed mode'):
        param_accis.modify_HVACoffVent(idf, 1)
    # and of the ACCIS of this version, with the programs SetInputData_<zone>
    for program in [program for program in idf.idfobjects['EnergyManagementSystem:Program']
                    if program.Name.startswith('SetInputData_')]:
        idf.removeidfobject(program)
    with pytest.raises(ValueError, match=f'the ACCIS of an earlier version of accim, which has no {NAME}'):
        param_accis.modify_HVACoffVent(idf, 1)


@pytest.mark.skipif(not SAMPLE_IDF.exists(), reason='needs the sample IDF of the repository')
def test_no_modifier_changes_a_model_with_the_changeover_of_a_development_version(tmp_path):
    # From 2026-12-23 to 2026-12-28 a zone could have a changeover from the cooling to the windows, which this version
    # does not know. Until 2026-12-29, modify_HVACoffVent wrote its input before it stopped, modify_VentCtrl said that
    # the model had no EMS programs of accim, and the others changed the model without a word (all of them: a new one
    # must do so too)
    idf = _model(tmp_path)
    program = idf.getobject('EnergyManagementSystem:Program', 'SetInputData_Block1_Zone2')
    program.obj[2:] = [*program.fieldvalues[2:], 'set MixedModeCtrl = 2', 'set ChangeoverTempDiff = 2']
    before = _programs(idf)
    modifiers = {name: function for name, function in vars(param_accis).items()
                 if name.startswith('modify_') and inspect.isfunction(function)}
    assert len(modifiers) > 45
    # (the values that 1 is not valid for, and some others of the first ones)
    values = {'modify_HVACoffVent': (1, 0), 'modify_MixedModeCtrl': (1,), 'modify_VentCtrl': (4, 2),
              'modify_ComfStand': (2, 23, 99), 'modify_CustAST_alpha': (0.8,), 'modify_AlphaIndoor': (0.8,),
              'modify_DriftMode': ('rate', 'none'), 'modify_StaticAHST': (20,), 'modify_StaticACST': (28,)}
    others = {'modify_custom_regime': (1, 'slope')}
    for name, modify in modifiers.items():
        for value in values.get(name, (1,)):
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')   # (the names of before)
                with pytest.raises(ValueError, match="'Block1_Zone2' has the changeover .* of a development version"):
                    modify(idf, value, *others.get(name, ()))
            assert _programs(idf) == before, (name, value)
