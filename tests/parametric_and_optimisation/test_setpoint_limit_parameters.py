"""Tests for the parameters of the minimum and maximum of the setpoints of the parametric module (proposal B5 of accim
1.2.0, accim.sim.ems.setpoint_limits): ``heating_setpoint_minimum`` and ``cooling_setpoint_maximum``, with the accim
predefined models and the accim custom models. tests/core/test_setpoint_limits.py checks what their modifiers do to a
model. And for the pairs of values that a study writes one after the other: those two, and the static setpoints."""
import pickle
import shutil
import warnings
from pathlib import Path

import pytest

from accim.parametric_and_optimisation import parameters, params_dicts
from accim.parametric_and_optimisation.funcs_for_besos import param_accis
from accim.parametric_and_optimisation.main import OptimisationSimulation, ParametricSimulation
from accim.sim.ems.inputs import input_programs, read_inputs, set_inputs

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
needs_idd = pytest.mark.skipif(not SAMPLE_IDF.exists(), reason='needs the sample IDF of the repository')

NAMES = {'heating_setpoint_minimum': param_accis.modify_AHSTmin,
         'cooling_setpoint_maximum': param_accis.modify_ACSTmax}


def _simulation(parameters_type):
    return ParametricSimulation(buildings=None, epws=['Test.epw'], parameters_type=parameters_type,
                                bypass_add_accis=True)


def test_the_parameters_of_the_minimum_and_maximum_of_the_setpoints():
    for name, modifier in NAMES.items():
        assert params_dicts.accim_predef_model_params[name] is modifier
        assert params_dicts.accim_custom_model_params[name] is modifier
        assert params_dicts.all_params[name] is modifier
        assert name in parameters.get_available_params_accim_predef_models()
        assert name in parameters.get_available_params_accim_custom_models()
    for parameters_type in ('accim predefined model', 'accim custom model'):
        assert set(NAMES) <= set(_simulation(parameters_type).get_available_parameters())
    # Not with the PMV-based setpoints, which have neither minimum nor maximum (decision D5 of accim 1.2.0)
    for parameters_type in ('apmv setpoints', 'epmv setpoints'):
        assert not set(NAMES) & set(_simulation(parameters_type).get_available_parameters())
    # Their names are case-insensitive, and they have no names of accim 0.x, only those of the development of 1.2.0
    assert params_dicts.resolve_parameter_name('Heating_Setpoint_Minimum') == 'heating_setpoint_minimum'
    assert {old for old, new in params_dicts.LEGACY_PARAMETER_NAMES.items() if new in NAMES} == {
        'heating_setpoint_floor', 'cooling_setpoint_ceiling'}


def test_the_wrappers_and_the_descriptors_of_the_minimum_and_maximum():
    assert parameters.HeatingSetpointMinimum().name == 'heating_setpoint_minimum'
    assert parameters.CoolingSetpointMaximum().name == 'cooling_setpoint_maximum'
    # A range with a tuple, options with a list
    descriptor = parameters.accis_parameter('heating_setpoint_minimum', (18, 21)).value_descriptors[0]
    assert (descriptor.name, descriptor.min, descriptor.max) == ('heating_setpoint_minimum', 18, 21)
    descriptor = parameters.accis_parameter('cooling_setpoint_maximum', [25.5, 26.0, 27.0]).value_descriptors[0]
    assert descriptor.name == 'cooling_setpoint_maximum' and list(descriptor.options) == [25.5, 26.0, 27.0]


def test_the_names_of_the_development_of_accim_1_2_0():
    # Task H1 of the review of 1.2.0: the modifiers of heating_setpoint_floor and cooling_setpoint_ceiling are
    # deprecated aliases of the new ones
    for old, new in ((param_accis.modify_AHSTfloor, param_accis.modify_AHSTmin),
                     (param_accis.modify_ACSTceil, param_accis.modify_ACSTmax)):
        assert old.__wrapped__ is new
    calls = []
    original = param_accis._set_setpoint_limit
    try:
        param_accis._set_setpoint_limit = lambda idf, variable, value, check_pair: calls.append((variable, value))
        with pytest.warns(DeprecationWarning, match='param_accis.modify_AHSTfloor is deprecated since accim 1.2.0'):
            param_accis.modify_AHSTfloor(None, 20)
        with pytest.warns(DeprecationWarning, match='param_accis.modify_ACSTceil is deprecated since accim 1.2.0'):
            param_accis.modify_ACSTceil(None, 26)
    finally:
        param_accis._set_setpoint_limit = original
    assert calls == [('AHSTmin', 20), ('ACSTmax', 26)]
    # The old names of the parameters give the new ones
    with pytest.warns(DeprecationWarning, match="'heating_setpoint_floor' is deprecated since accim 1.2.0"):
        descriptor = parameters.accis_parameter('heating_setpoint_floor', (18, 21)).value_descriptors[0]
    assert descriptor.name == 'heating_setpoint_minimum'


def test_the_plans_with_the_names_of_the_development_of_accim_1_2_0():
    # Finding A23 of the self-audit of 2026-11-11: a plan with the columns heating_setpoint_floor and
    # cooling_setpoint_ceiling drops the rows whose minimum is not lower than the maximum, as with the new names
    # (before, their rule was skipped), and keeps its columns
    import pandas as pd

    plan = pd.DataFrame({'heating_setpoint_floor': [18.0, 26.0, 21.0],
                         'cooling_setpoint_ceiling': [27.0, 26.0, 20.0]})
    kept = param_accis.drop_invalid_param_combinations(plan)
    assert kept.index.tolist() == [0] and list(kept.columns) == list(plan.columns)
    renamed = plan.rename(columns={'heating_setpoint_floor': 'heating_setpoint_minimum',
                                   'cooling_setpoint_ceiling': 'cooling_setpoint_maximum'})
    assert param_accis.drop_invalid_param_combinations(renamed).index.tolist() == [0]


# -------------------------------------------------------- the pairs of values that a study writes one after the other

LIMITS = ('heating_setpoint_minimum', 'cooling_setpoint_maximum')
STATICS = ('static_heating_setpoint', 'static_cooling_setpoint')
VARIABLES = {'heating_setpoint_minimum': 'AHSTmin', 'cooling_setpoint_maximum': 'ACSTmax',
             'static_heating_setpoint': 'StaticAHST', 'static_cooling_setpoint': 'StaticACST'}
#: Two pairs of new values that are valid, in a model with a minimum of 20 °C, a maximum of 26 °C, and static setpoints
#: of 20 and 28 °C: in this order the new minimum crosses the old maximum, and in the other one the new static cooling
#: setpoint crosses the old static heating setpoint
VALID = {**dict(zip(LIMITS, (27, 30))), **dict(zip(STATICS, (15, 18)))}
#: And pairs that are not, with the values that their message says
CROSSED = [(dict(zip(LIMITS, (25, 24))), r'heating_setpoint_minimum \(25\) must be lower than '
                                         r'cooling_setpoint_maximum \(24\)'),
           (dict(zip(STATICS, (25, 24))), r'static_heating_setpoint \(25\) must be lower than '
                                          r'static_cooling_setpoint \(24\)'),
           # With the tolerance of the setpoints of the simulation, which another parameter can change
           ({**dict(zip(LIMITS, (22, 22.5))), 'setpoint_tolerance': 0.3},
            r'cooling_setpoint_maximum \(22.5\) must be at least twice the tolerance of the setpoints \(0.3 K\) above '
            r'heating_setpoint_minimum \(22\)'),
           ({**dict(zip(STATICS, (22, 22.5))), 'setpoint_tolerance': 0.3},
            r'static_cooling_setpoint \(22.5\) is too close to static_heating_setpoint \(22\) \(zone .*\) for the '
            r'tolerance of the setpoints \(0.3 K\)'),
           # That of the model is 0.1 K
           (dict(zip(STATICS, (22, 22.1))), r'static_cooling_setpoint \(22.1\) is too close to .*\(0.1 K\)')]


@pytest.fixture(scope='module')
def model(tmp_path_factory):
    from accim.sim.accis import add_accis_to_idf, load_idf, modify_accis, units_from_table
    from accim.utils import get_building

    path = tmp_path_factory.mktemp('pairs') / 'model.idf'
    shutil.copy(SAMPLE_IDF, path)
    idf = load_idf(path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(idf, script_type='vrf_mm', supply_air_temp_input_method='temperature difference',
                         output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                         setpoint_type='temperature', verbose=False)
        modify_accis(idf, comfort_standard=23, category=80, comfort_mode=0, hvac_mode=2, ventilation_control=0,
                     heating_setpoint_minimum=20, cooling_setpoint_maximum=26, static_heating_setpoint=20,
                     static_cooling_setpoint=28)
    with units_from_table():
        idf.save()
    return get_building(str(path))


class _Simulated(Exception):
    """A model arrives at EnergyPlus, which these tests do not run: the lines of its EMS programs."""


@pytest.fixture
def without_energyplus(monkeypatch, tmp_path):
    import besos.eplus_funcs as eplus_funcs

    from accim.parametric_and_optimisation import patches

    # The patches of accim first, so that they stay after the test
    patches._ensure_run_energyplus_copies_in_idf()
    patches._ensure_run_building_writes_all_digits()

    def run_energyplus(building_path, *args, **kwargs):
        raise _Simulated([line.split('!-')[0].strip(' ,;\n') for line in open(building_path)])

    monkeypatch.setattr(eplus_funcs, 'run_energyplus', run_energyplus)
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'Seville.epw').write_text('')


def _parametric(model, values):
    """The evaluation of a row of a parametric simulation, by its worker."""
    from accim.parametric_and_optimisation.worker import _run_single_evaluation_worker

    meter = {'kind': 'meter', 'key_name': 'Electricity:HVAC', 'frequency': 'Hourly', 'output_name': 'energy'}
    _run_single_evaluation_worker(model.idfname, 'Seville.epw', 'Seville', 'model', 'results', list(values), ['energy'],
                                  [meter], [], [], values, False, True, None, 'keep')


def _optimisation(model, values):
    """The evaluation of a candidate of an optimisation, by the evaluator of BESOS."""
    from besos.objectives import MeterReader

    study = OptimisationSimulation(buildings=None, epws=['Seville.epw'], parameters_type='accim predefined model',
                                   bypass_add_accis=True)
    study.buildings, study.building = [model], model
    study.set_parameters({name: [value] for name, value in values.items()})
    study.sim_outputs = [MeterReader(key_name='Electricity:HVAC', frequency='Hourly', name='energy')]
    study.set_problem(minimize_outputs=[True])
    study.set_evaluator(epw='Seville.epw', out_dir='results', building=model)(list(values.values()))


@needs_idd
@pytest.mark.filterwarnings('ignore')
@pytest.mark.parametrize('evaluate', [_parametric, _optimisation])
@pytest.mark.parametrize('names', [list(VALID), list(VALID)[::-1]], ids=['first the limits', 'last the limits'])
def test_the_valid_pairs_work_in_any_order(model, without_energyplus, evaluate, names):
    # Until 2026-12-29, both orders were a ValueError, with a value of the study and the old one of the model
    with pytest.raises(_Simulated) as simulated:
        evaluate(model, {name: VALID[name] for name in names})
    [lines] = simulated.value.args
    for name, value in VALID.items():
        # In the programs of the two zones
        assert lines.count(f'set {VARIABLES[name]} = {value}') == 2, name


@needs_idd
@pytest.mark.filterwarnings('ignore')
@pytest.mark.parametrize('evaluate', [_parametric, _optimisation])
@pytest.mark.parametrize('values, message', CROSSED, ids=[
    'the limits', 'the static setpoints', 'the tolerance', 'the static setpoints with the tolerance',
    'the static setpoints with the tolerance of the model'])
def test_a_pair_that_crosses_is_not_simulated(model, without_energyplus, evaluate, values, message):
    with pytest.raises(ValueError, match=message):
        evaluate(model, values)


@needs_idd
def test_the_pairs_of_a_model_with_ems_objects_of_its_own(model):
    # The parameters are tried in a copy of these models when they are set
    import copy

    own = copy.deepcopy(model)
    own.newidfobject('EnergyManagementSystem:GlobalVariable', Erl_Variable_1_Name='MyVariable')
    study = _simulation('accim predefined model')
    study.buildings, study.building = [own], own
    study.set_parameters({name: [value] for name, value in VALID.items()})
    assert read_inputs(next(iter(input_programs(own).values())))['AHSTmin'] == 20


@needs_idd
def test_the_modifiers_look_at_the_pair_unless_a_study_uses_them(model):
    import copy

    for pair in params_dicts.SETPOINT_PAIRS:
        for name in pair:
            assert params_dicts.study_modifier(name).keywords == {'check_pair': False}
            pickle.loads(pickle.dumps(params_dicts.study_modifier(name)))
    assert params_dicts.study_modifier('comfort_mode') is param_accis.modify_ComfMod
    changed = copy.deepcopy(model)
    # In a script, each modifier looks at the value that the model has, as before
    with pytest.raises(ValueError, match=r'heating_setpoint_minimum \(27\) must be lower than .* \(26\)'):
        params_dicts.all_params['heating_setpoint_minimum'](changed, 27)
    param_accis.check_setpoint_pairs(changed)
    params_dicts.study_modifier('heating_setpoint_minimum')(changed, 27)
    with pytest.raises(ValueError, match=r'heating_setpoint_minimum \(27\) must be lower than .* \(26\) \(zone'):
        param_accis.check_setpoint_pairs(changed)
    # What is not a model of eppy (an epJSON model, a dictionary) has nothing to look at, and the value of an expression
    # that the user wrote in the program of a zone is not known
    param_accis.check_setpoint_pairs({'Zone': {}})
    for program in input_programs(changed).values():
        set_inputs(program, {'AHSTmin': 'MyVariable + 7', 'StaticACST': 'MyVariable'})
    param_accis.check_setpoint_pairs(changed)
