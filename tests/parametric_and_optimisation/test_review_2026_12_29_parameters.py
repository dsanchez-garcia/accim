"""The options and the order of the parameters of a study, looked at when they are set: what no simulation could do, or
what would give the same simulation for all the options of a parameter without saying it. No simulation is run."""
import shutil
import warnings
from pathlib import Path

import numpy as np
import pytest

from accim.parametric_and_optimisation import parameters, params_dicts
from accim.parametric_and_optimisation.funcs_for_besos import param_accis, param_apmv
from accim.parametric_and_optimisation.main import _CUSTOM_MODEL_COMBINED_PARAMETERS, ParametricSimulation
from accim.sim.ems.inputs import input_programs, read_inputs

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
needs_idd = pytest.mark.skipif(not SAMPLE_IDF.exists(), reason='needs the sample IDF of the repository')
LEGACY_IDF = next((SAMPLE_IDF.parents[2] / 'jupyter_notebooks' / 'runEp').glob('TestModel_V2510*.idf'), None)


def _model(tmp_path, accis=True):
    from accim.sim.accis import add_accis_to_idf, load_idf

    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    idf = load_idf(tmp_path / 'model.idf')
    if accis:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            add_accis_to_idf(idf, script_type='vrf_mm', supply_air_temp_input_method='temperature difference',
                             output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                             setpoint_type='temperature', verbose=False)
    return idf


def _study(models=None, parameters_type='accim predefined model'):
    study = ParametricSimulation(buildings=None, epws=['Seville.epw'], parameters_type=parameters_type,
                                 bypass_add_accis=True)
    if models:
        study.buildings, study.building = models, models[0]
    return study


def _options(study):
    descriptors = [parameter.value_descriptors[0] for parameter in study.parameters_list]
    return {descriptor.name: list(descriptor.options) for descriptor in descriptors}


def _inputs(idf):
    return read_inputs(next(iter(input_programs(idf).values())))


def _prepared(idf, parameters_type='accim predefined model', **arguments):
    """The model as a study prepares it."""
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        study = ParametricSimulation(buildings=[idf], epws=['Seville.epw'], parameters_type=parameters_type,
                                     output_frequencies=['hourly'], script_type='vrf_mm', verbose=False, **arguments)
    return study.building


#: The arguments that a study does not vary, in the inputs of a zone: the defaults of AddAccis, and those of
#: add_accis_to_idf
OF_ADDACCIS = {'ACSTtol': -0.1, 'AHSTtol': 0.1, 'MinOToffset': 50, 'MaxWindSpeed': 50}
OF_ADD_ACCIS_TO_IDF = {'ACSTtol': -0.25, 'AHSTtol': 0.25, 'MinOToffset': 7, 'MaxWindSpeed': 6}


def _not_varied(idf):
    """Those arguments, which are the same in all the zones."""
    [values] = {tuple(read_inputs(program)[name] for name in OF_ADDACCIS) for program in input_programs(idf).values()}
    return dict(zip(OF_ADDACCIS, values))


# ----------------------------------------------------------------------------- the arguments that a study does not vary

@needs_idd
def test_the_arguments_that_a_study_does_not_vary_are_those_of_an_output_idf(tmp_path, monkeypatch):
    # Until 2026-12-29, the tolerance, the minimum outdoor temperature offset and the maximum wind speed were those of
    # add_accis_to_idf(): 0.25 K, 7 K and 6 m/s. And until 2026-12-31, its ventilation control, 0; AddAccis asked it
    from accim.sim.accis import AddAccis, load_idf

    monkeypatch.chdir(tmp_path)
    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        job = AddAccis(idfs=['model.idf'], script_type='vrf_mm', supply_air_temp_input_method='temperature difference',
                       output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                       make_outputs_dataframe=False, setpoint_type='temperature', comfort_standard=[1], category=[1],
                       comfort_mode=[2], hvac_mode=[2], verbose=False, confirm=True)
    [output_idf] = job.output_idfs.paths.values()
    expected = _inputs(load_idf(output_idf))
    assert expected['VentCtrl'] == 4
    assert {name: expected[name] for name in OF_ADDACCIS} == OF_ADDACCIS
    for parameters_type in ('accim predefined model', 'accim custom model'):
        idf = _prepared(_model(tmp_path, accis=False), parameters_type)
        assert _not_varied(idf) == OF_ADDACCIS
        inputs = _inputs(idf)
        different = {name for name in {**expected, **inputs} if inputs.get(name) != expected.get(name)}
        # On purpose: the coefficients of the custom model are those of ASHRAE 55 (AddAccis has zeros, with which
        # EnergyPlus stops), and the static setpoints of JPN Aqilah 2025, which an output IDF of another comfort
        # standard does not have, are those that it would have
        assert different == ({variable for variable, _ in param_accis.CUSTOM_MODEL_VARIABLES.values()}
                             | {'StaticAHST', 'StaticACST'})


@needs_idd
def test_the_models_of_the_hooks_have_those_arguments_too(tmp_path, monkeypatch):
    pytest.importorskip('pythermalcomfort')
    monkeypatch.chdir(tmp_path)
    assert _not_varied(_prepared(_model(tmp_path, accis=False), 'athb setpoints')) == OF_ADDACCIS


@needs_idd
def test_a_study_keeps_the_arguments_of_a_model_with_the_accis(tmp_path, monkeypatch):
    from accim.sim.accis import modify_accis

    monkeypatch.chdir(tmp_path)
    # Those of add_accis_to_idf() are those that the user of that function has
    assert _not_varied(_prepared(_model(tmp_path))) == OF_ADD_ACCIS_TO_IDF
    for arguments in ({}, {'bypass_add_accis': True}):
        idf = _model(tmp_path)
        modify_accis(idf, setpoint_tolerance=0.3, max_wind_speed=4)
        before = _inputs(idf)
        assert _inputs(_prepared(idf, **arguments)) == before
        assert _not_varied(idf) == {'ACSTtol': -0.3, 'AHSTtol': 0.3, 'MinOToffset': 50, 'MaxWindSpeed': 4}


@needs_idd
def test_the_parameters_and_modify_accis_change_the_arguments_of_a_model_of_a_study(tmp_path, monkeypatch):
    from accim.sim.accis import modify_accis

    monkeypatch.chdir(tmp_path)
    idf = _prepared(_model(tmp_path, accis=False))
    for (name, value) in (('setpoint_tolerance', 0.2), ('min_outdoor_temp_offset', 5), ('max_wind_speed', 8)):
        params_dicts.study_modifier(name)(idf, value)
    changed = {'ACSTtol': -0.2, 'AHSTtol': 0.2, 'MinOToffset': 5, 'MaxWindSpeed': 8}
    assert _not_varied(idf) == changed
    # What modify_accis does not change stays, the coefficients of the custom model too: before, the first call gave
    # them the zeros of AddAccis
    modify_accis(idf, comfort_standard=99, category=80, comfort_mode=3, max_wind_speed=10)
    assert _not_varied(idf) == {**changed, 'MaxWindSpeed': 10}
    assert param_accis.get_custom_model_arguments(idf)['custom_slope'] == 0.31


#: The coefficients of a custom model of the user, two of them 0, and those that a study gives if nobody gives others
OF_THE_USER = {'custom_slope': 0.25, 'custom_intercept': 19, 'custom_cooling_offset': 2, 'custom_heating_offset': 0,
               'custom_cooling_upper_limit': 30, 'custom_cooling_lower_limit': 0, 'custom_heating_upper_limit': 30,
               'custom_heating_lower_limit': 0}
OF_ASHRAE_55 = {'custom_slope': 0.31, 'custom_intercept': 17.8, 'custom_cooling_offset': 3.5,
                'custom_heating_offset': -3.5, 'custom_cooling_upper_limit': 33.5, 'custom_cooling_lower_limit': 10,
                'custom_heating_upper_limit': 33.5, 'custom_heating_lower_limit': 10}


@needs_idd
@pytest.mark.parametrize('bypass_add_accis', [True, False])
def test_a_study_keeps_the_custom_model_of_the_user(tmp_path, monkeypatch, capsys, bypass_add_accis):
    # Until 2026-12-29, the coefficients that the study does not vary were always those of ASHRAE 55
    from accim.sim.accis import modify_accis

    monkeypatch.chdir(tmp_path)
    of_the_user, of_ashrae_55 = OF_THE_USER, OF_ASHRAE_55
    # The coefficients of the user, a part of them, and a model of another comfort standard
    models = [_model(tmp_path) for _ in range(3)]
    modify_accis(models[0], comfort_standard=99, category=80, comfort_mode=3, **of_the_user)
    part = {'custom_slope': 0.25, 'custom_intercept': 19}
    modify_accis(models[1], comfort_standard=99, category=80, comfort_mode=3, **part)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        study = ParametricSimulation(buildings=models, epws=['Seville.epw'], parameters_type='accim custom model',
                                     output_frequencies=['hourly'], script_type='vrf_mm', verbose=False,
                                     bypass_add_accis=bypass_add_accis)
    capsys.readouterr()
    # The parameters can be set again. In the third model, those of the study are 0 until each simulation gives them
    for options, of_the_study in (({'custom_slope': [0.2, 0.3]}, ['custom_slope']),
                                  ({'custom_offset': [2, 3]}, ['custom_cooling_offset', 'custom_heating_offset'])):
        study.set_parameters(options)
        assert ([param_accis.get_custom_model_arguments(model) for model in study.buildings]
                == [of_the_user, {**of_ashrae_55, **part}, {**of_ashrae_55, **dict.fromkeys(of_the_study, 0)}])
        assert [{_inputs(model)[name] for name in ('ComfStand', 'CAT', 'ComfMod')} for model in study.buildings
                ] == [{99, 80, 3}] * 3
    assert 'WARNING: Default values applied' in capsys.readouterr().out
    # Without anything to set, it says nothing
    study = _study(models[:1], 'accim custom model')
    study.set_parameters({'custom_slope': [0.2, 0.3]})
    assert param_accis.get_custom_model_arguments(models[0]) == of_the_user
    assert 'Default values' not in capsys.readouterr().out


def _coefficients(inputs):
    return {name: inputs[variable] for name, (variable, _) in param_accis.CUSTOM_MODEL_VARIABLES.items()}


@needs_idd
def test_a_study_keeps_the_custom_model_of_some_zones(tmp_path, monkeypatch, capsys):
    # Until 2027-01-01, if one zone of a model did not have it, all of them lost their coefficients. The message said
    # that they had not been defined
    from accim.sim.accis import modify_accis

    monkeypatch.chdir(tmp_path)
    idf = _model(tmp_path)
    of_the_study, of_the_user = input_programs(idf)
    modify_accis(idf, zone_arguments={of_the_user: dict(comfort_standard=99, category=80, comfort_mode=3,
                                                        **OF_THE_USER)})
    study = _study([idf], 'accim custom model')
    for options, varied in (({'custom_slope': [0.2, 0.3]}, ['custom_slope']),
                            ({'custom_offset': [2, 3]}, ['custom_cooling_offset', 'custom_heating_offset'])):
        study.set_parameters(options)
        inputs = {zone: read_inputs(program) for zone, program in input_programs(idf).items()}
        assert {(own['ComfStand'], own['CAT'], own['ComfMod']) for own in inputs.values()} == {(99, 80, 3)}
        assert _coefficients(inputs[of_the_user]) == OF_THE_USER
        # (those that the study varies are 0 until each simulation gives them, to all the zones)
        assert _coefficients(inputs[of_the_study]) == {**OF_ASHRAE_55, **dict.fromkeys(varied, 0)}
        said = capsys.readouterr().out
        assert f"have not been defined yet (i.e. the value is 0): [" in said
        assert f"]. Only in the zones ['{of_the_study}'] of " in said and of_the_user not in said


@pytest.mark.skipif(LEGACY_IDF is None, reason='needs the output IDF of accim 0.x of the repository')
def test_a_study_keeps_the_custom_model_of_a_model_of_accim_0_x(tmp_path, capsys):
    from accim.utils import get_building

    shutil.copy(LEGACY_IDF, tmp_path / 'legacy.idf')
    legacy = get_building(str(tmp_path / 'legacy.idf'))
    param_accis.give_custom_model(legacy)
    param_accis.set_custom_model_arguments(legacy, {'': OF_THE_USER})
    _study([legacy], 'accim custom model').set_parameters({'custom_slope': [0.2, 0.3]})
    assert param_accis.get_custom_model_arguments(legacy) == OF_THE_USER
    assert 'Default values' not in capsys.readouterr().out
    param_accis.modify_ComfStand(legacy, 2)
    _study([legacy], 'accim custom model').set_parameters({'custom_slope': [0.2, 0.3]})
    assert param_accis.get_custom_model_arguments(legacy) == {**OF_ASHRAE_55, 'custom_slope': 0}


# -------------------------------------------------------------- the comfort standard, the category and the comfort mode

@needs_idd
def test_the_comfort_standards_of_a_study_have_the_category_and_the_comfort_mode_of_the_model(tmp_path):
    # EnergyPlus stops with them, with an error of the EMS that does not say why: the first options are those of the
    # example of the documentation, and the predefined models have the category 1 and the comfort mode 2
    study = _study([_model(tmp_path)])
    for (options, message) in (
            ({'comfort_standard': [1, 2]}, "comfort standard 2 has no category 1 .*Add the parameter 'category'"),
            ({'comfort_standard': [1, 4], 'category': [1, 2]}, "standard 4 has no comfort mode 2 .*'comfort_mode'"),
            ({'category': [80]}, "comfort standard 1 has no category 80 .*Add the parameter 'comfort_standard'"),
            ({'comfort_mode': [2, 1.5]}, "standard 1 has no comfort mode 1.5 .*'comfort_standard'"),
            # The custom model has the comfort mode 3 only
            ({'comfort_standard': [1, 99]}, "comfort standard 99 has no comfort mode 2 .*'comfort_mode'")):
        with pytest.raises(ValueError, match=message):
            study.set_parameters(options)

    for options in ({'comfort_standard': [1, 2], 'category': [1, 80]}, {'comfort_mode': [0, 1, 2, 3]},
                    {'category': [1, 2, 3]}, {'comfort_standard': [1, 4], 'category': [1, 2], 'comfort_mode': [2, 3]},
                    # ESP CTE has neither categories nor comfort modes, and INT ISO7730 no comfort modes
                    {'comfort_standard': [0, 1]}, {'comfort_standard': [0, 22], 'category': [1, 2]},
                    # The custom model, which has no categories
                    {'comfort_standard': [99], 'comfort_mode': [3]}):
        study.set_parameters(options)
        assert _options(study) == options


@needs_idd
def test_the_category_of_the_model_or_of_an_additional_parameter_counts(tmp_path):
    idf = _model(tmp_path)
    study = _study([idf])
    param_accis.modify_CAT(idf, 80)
    with pytest.raises(ValueError, match='comfort standard 1 has no category 80'):
        study.set_parameters({'comfort_standard': [1, 2]})
    study.set_parameters({'comfort_standard': [2, 3]})
    study.set_parameters({'comfort_standard': [1, 2]},
                         additional_params=[parameters.accis_parameter('category', [1, 80])])
    assert _options(study) == {'comfort_standard': [1, 2], 'category': [1, 80]}


def test_the_options_that_do_not_exist():
    study = _study()
    for (options, message) in (({'comfort_standard': [1, 25]}, "'comfort_standard' has options that do not exist: 25"),
                               # A day of July with another energy, without a message
                               ({'hvac_mode': [2, 3]}, "'hvac_mode' has options that do not exist: 3"),
                               ({'ventilation_control': [9, 0]}, "'ventilation_control' has .*exist: 9")):
        with pytest.raises(ValueError, match=message):
            study.set_parameters(options)


@needs_idd
def test_the_comfort_standard_of_a_hook_is_refused_when_the_parameters_are_set(tmp_path):
    with pytest.raises(ValueError, match='cannot give comfort standard 24'):
        _study([_model(tmp_path)]).set_parameters({'comfort_standard': [1, 24], 'category': [1, 80]})


# ----------------------------------------------------------------------------------- the options that are not numbers

def test_the_dates_and_the_names_of_the_options():
    # They were a ValueError, "could not convert string to float: '01/05'", although the modifiers take them
    study = _study()
    study.set_parameters({'cooling_season_start': ['01/05', 152], 'cooling_season_end': ['30/09'],
                          'mixed_mode_control': ['default', 'rule'], 'drift_mode': ['none', 'window', 1]})
    assert _options(study) == {'cooling_season_start': [121, 152], 'cooling_season_end': [273],
                               'mixed_mode_control': [0, 1], 'drift_mode': [0, 2, 1]}
    custom = _study(parameters_type='accim custom model')
    assert param_accis.option_numbers('custom_outdoor_metric', ['pmot', 'ndrm', 3]) == [0, 5, 3]
    assert 'custom_outdoor_metric' in custom.get_available_parameters()
    for (options, message) in (({'cooling_season_start': ['32/05']}, 'cooling_season_start must be a date'),
                               ({'mixed_mode_control': ['other']}, "must be 'default' or 'rule'"),
                               ({'max_wind_speed': ['a']}, "'max_wind_speed' must be numbers, not 'a'")):
        with pytest.raises(ValueError, match=message):
            study.set_parameters(options)


@needs_idd
def test_the_modifiers_of_the_season_and_of_the_opening_factor(tmp_path):
    idf = _model(tmp_path)
    # A date of numpy was written as it is, and Erl divides it: 1/5 = 0.2
    param_accis.modify_CoolSeasonStart(idf, np.str_('01/05'))
    param_accis.modify_CoolSeasonEnd(idf, '30/09')
    assert (_inputs(idf)['CoolSeasonStart'], _inputs(idf)['CoolSeasonEnd']) == (121, 273)
    param_accis.modify_CoolSeasonStart(idf, 100)
    with pytest.raises(ValueError, match='cooling_season_start must be'):
        param_accis.modify_CoolSeasonStart(idf, '400')
    assert _inputs(idf)['CoolSeasonStart'] == 100
    param_accis.modify_MultiplierVOF(idf, 0.4)
    for value in (-0.1, 1.5, 'a'):
        with pytest.raises(ValueError, match='min_opening_factor must be'):
            param_accis.modify_MultiplierVOF(idf, value)
    assert _inputs(idf)['MultiplierVOF'] == 0.4


# --------------------------------------------------------------- the parameters that replace the options of others

@pytest.mark.parametrize('combined, others', [
    ('custom_offset', ('custom_cooling_offset', 'custom_heating_offset')),
    ('custom_upper_limit', ('custom_cooling_upper_limit', 'custom_heating_upper_limit')),
    ('custom_lower_limit', ('custom_cooling_lower_limit', 'custom_heating_lower_limit')),
    ('adaptive_coefficient', ('adaptive_coefficient_cooling', 'adaptive_coefficient_heating')),
    ('pmv_setpoint', ('pmv_cooling_setpoint', 'pmv_heating_setpoint')),
])
def test_a_parameter_does_not_replace_the_options_of_another_one(combined, others):
    # The simulations apply the parameters in the order of the study: with the combined one at the end, the options of
    # the other one gave the same simulation
    for name in others:
        params_dicts.check_order([combined, name, 'x'])
        with pytest.raises(ValueError, match=f"options of '{name}' would have no effect"):
            params_dicts.check_order(['x', name, combined])
    params_dicts.check_order(others)


def test_the_comfort_standard_goes_before_the_outdoor_metric_of_the_custom_model():
    # In a model of AUS Williamson (13), whose mean is that of its comfort model, the value of custom_outdoor_metric
    # was that of 13 again before comfort_standard = 99 came
    for name in ('custom_outdoor_metric', 'custom_alpha', 'custom_days'):
        params_dicts.check_order(['x', 'comfort_standard', name])
        with pytest.raises(ValueError, match=f"'{name}' is that of the custom model.*Give 'comfort_standard' before"):
            params_dicts.check_order(['x', name, 'comfort_standard'])


def test_the_order_of_the_parameters_of_a_study():
    study = _study(parameters_type='apmv setpoints')
    with pytest.raises(ValueError, match="'pmv_setpoint' sets the values of 'pmv_cooling_setpoint' too"):
        study.set_parameters({'pmv_cooling_setpoint': [0.5, 0.7], 'pmv_setpoint': [0.2]})
    with pytest.raises(ValueError, match="'pmv_setpoint' sets the values of 'pmv_heating_setpoint' too"):
        study.set_parameters({'pmv_heating_setpoint': [-0.5, -0.7]},
                             additional_params=[parameters.accis_parameter('pmv_setpoint', [0.2])])
    study.set_parameters({'pmv_setpoint': [0.2], 'pmv_cooling_setpoint': [0.5, 0.7]})
    assert _options(study) == {'pmv_setpoint': [0.2], 'pmv_cooling_setpoint': [0.5, 0.7]}
    assert set(_CUSTOM_MODEL_COMBINED_PARAMETERS) <= set(params_dicts.COMBINED_PARAMETERS)
    for (combined, others) in params_dicts.COMBINED_PARAMETERS.items():
        assert {combined, *others} <= set(params_dicts.all_params)


# ----------------------------------------------------------------------------------------- the models without them

@needs_idd
def test_the_parameters_of_the_pmv_setpoints_need_them(tmp_path):
    # They changed nothing, without saying it: all the simulations of the study were the same
    idf = _model(tmp_path, accis=False)
    for (name, value) in (('adaptive_coefficient', 0.3), ('adaptive_coefficient_cooling', 0.3),
                          ('adaptive_coefficient_heating', 0.3), ('pmv_setpoint', 0.5), ('pmv_cooling_setpoint', 0.5),
                          ('pmv_heating_setpoint', -0.5), ('expectancy_factor', 0.7)):
        with pytest.raises(ValueError, match=f"no setpoints based on the PMV .*parameter '{name}'"):
            params_dicts.all_params[name](idf, value)
    assert param_apmv._get_apmv_input_programs_by_target(idf) == {}


def test_the_name_of_the_parameter_of_a_regime_is_in_lower_case():
    parameter = parameters.CustomRegimeParameter(1, 'Slope')
    assert (parameter.name, parameter.field, parameter.regime) == ('custom_regime_1_slope', 'slope', 1)
