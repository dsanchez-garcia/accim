"""Tests for the parameters ``hvac_off_with_windows_open`` and ``mixed_mode_control`` of the parametric module in a
model whose zones have thermal comfort (Fanger) thermostats, which do not follow the setpoint temperatures of the ACCIS
through which both options act (:mod:`accim.sim.ems.thermal_comfort_zones`, decided by the author on 2026-12-26).

Their modifiers (``modify_HVACoffVent`` and ``modify_MixedModeCtrl``) write the inputs of all the zones directly,
and until that day they wrote them in such zones without a word, where the HVAC system goes on heating and cooling
with the windows open (the fourth review of the mixed mode of the setpoints based on the PMV, 2026-12-25). They refuse
them now, and a study finds it when its parameters are set, not in the first simulation that would write them.
tests/core/test_thermal_comfort_zones.py checks the other ways in which a zone could get them."""
import collections
import shutil
import types
import warnings
from pathlib import Path

import pytest

from accim.energyplus import default_energyplus_folder
from accim.parametric_and_optimisation import parameters
from accim.parametric_and_optimisation.funcs_for_besos import param_accis
from accim.parametric_and_optimisation.main import ParametricSimulation

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
needs_idd = pytest.mark.skipif(
    not ((default_energyplus_folder('25.1') / 'Energy+.idd').exists() and SAMPLE_IDF.exists()),
    reason='needs EnergyPlus 25.1 and the sample IDF of the repository')
ZONES = ('Block1_Zone1', 'Block1_Zone2')
HVAC_OFF, CONTROL = 'hvac_off_with_windows_open', 'mixed_mode_control'
#: The message names the model by its file
REFUSED = (r"needs? the setpoint temperatures of the ACCIS in control of the zones that get (it|them): the zones "
           r"\['Block1_Zone2', 'Block1_Zone1'\] of model\.idf have thermal comfort \(Fanger\) thermostats")


class _StandIn(types.SimpleNamespace):
    """A model with the objects that the modifiers read before they refuse it, by type: no EnergyPlus is needed for
    it, so its tests run in the workflow of GitHub too."""

    def getobject(self, object_type, name):
        for obj in self.idfobjects[object_type]:
            if str(obj.Name).upper() == str(name).upper():
                return obj
        return None


def _stand_in(thermostats=True, **attributes):
    """A model with the ACCIS in mixed mode (its program SetVST and the programs of the inputs of two zones, with
    their EMS sensors of the operative temperature) and, unless told otherwise, a thermal comfort thermostat in
    each zone."""
    def obj(*values, **more):
        return types.SimpleNamespace(fieldvalues=list(values), Name=values[1], **more)

    objects = collections.defaultdict(list)
    objects['EnergyManagementSystem:Program'] = [obj('EnergyManagementSystem:Program', 'SetVST')] + [
        obj('EnergyManagementSystem:Program', f'SetInputData_{zone}', 'set ComfStand = 1', 'set HVACmode = 2')
        for zone in ZONES]
    objects['EnergyManagementSystem:Sensor'] = [
        obj('EnergyManagementSystem:Sensor', f'{zone}_OpT', zone.replace('_', ':'), 'Zone Operative Temperature',
            OutputVariable_or_OutputMeter_Index_Key_Name=zone.replace('_', ':')) for zone in ZONES]
    if thermostats:
        objects['ZoneControl:Thermostat:ThermalComfort'] = [
            obj('ZoneControl:Thermostat:ThermalComfort', f"{zone.replace('_', ':')} Comfort Control",
                zone.replace('_', ':')) for zone in reversed(ZONES)]
    return _StandIn(idfobjects=objects, **attributes)


def _lines(model):
    return {str(program.Name): list(program.fieldvalues) for program in
            model.idfobjects['EnergyManagementSystem:Program']}


def test_the_modifiers_refuse_them_without_a_model_of_eppy():
    model = _stand_in(idfname='C:/studies/office.idf')
    before = _lines(model)
    for modify, value, argument in ((param_accis.modify_HVACoffVent, 1, HVAC_OFF),
                                    (param_accis.modify_MixedModeCtrl, 1, CONTROL)):
        with pytest.raises(ValueError) as refused:
            modify(model, value)
        message = str(refused.value)
        # The message names the model, and its advice is that of the parametric module, which writes the options in
        # all the zones (the fifth review of 2026-12-26: it gave that of zone_arguments, which a study has not)
        assert message.startswith(f"{argument} needs the setpoint temperatures of the ACCIS in control of the zones "
                                  f"that get it: the zones ['Block1_Zone1', 'Block1_Zone2'] of office.idf have "
                                  f"thermal comfort (Fanger) thermostats"), message
        assert 'this model cannot have it as a parameter of a study' in message and 'zone_arguments' not in message
        assert _lines(model) == before


def test_a_study_looks_at_its_models_without_a_model_of_eppy():
    # The models of a study given after it is made, as the tests of its plans do
    def study(*models):
        simulation = ParametricSimulation(buildings=None, epws=['Test.epw'], bypass_add_accis=True,
                                          parameters_type='accim predefined model')
        simulation.buildings = list(models)
        simulation.building = models[0] if models else None
        return simulation

    free, refused_model = _stand_in(thermostats=False), _stand_in()
    # The second model of the study is the one that cannot take them
    with pytest.raises(ValueError, match=rf"^{HVAC_OFF} needs .* of the model 2 of the 2 have thermal comfort"):
        study(free, refused_model).set_parameters(accis_params_dict={HVAC_OFF: [0, 1]})
    with pytest.raises(ValueError, match=rf'^{CONTROL} needs .* this model cannot have it as a parameter'):
        study(refused_model).set_parameters(accis_params_dict={CONTROL: [1, 2]})
    simulation = study(free)
    simulation.set_parameters(accis_params_dict={HVAC_OFF: [0, 1], CONTROL: [1, 2]})
    assert len(simulation.parameters_list) == 2
    # A study with an empty list of models (its model is then a list: an AttributeError until that review)
    simulation = ParametricSimulation(buildings=[], epws=['Test.epw'], bypass_add_accis=True,
                                      parameters_type='accim predefined model')
    simulation.set_parameters(accis_params_dict={HVAC_OFF: [0, 1], CONTROL: [1, 2]})
    assert len(simulation.parameters_list) == 2


def test_a_study_says_that_these_zones_do_not_follow_its_setpoints():
    # All the simulations of a comfort standard would use the same heating and cooling (2027-01-01)
    def said(model, **values):
        simulation = ParametricSimulation(buildings=None, epws=['Test.epw'], bypass_add_accis=True,
                                          parameters_type='accim predefined model')
        simulation.buildings, simulation.building = [model], model
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            simulation.set_parameters(accis_params_dict=values)
        assert len(simulation.parameters_list) == len(values)
        return [str(warning.message) for warning in caught if 'do not follow the setpoint' in str(warning.message)]

    [message] = said(_stand_in(idfname='C:/studies/office.idf'), heating_setpoint_minimum=[18, 20])
    assert message.startswith("The zones ['Block1_Zone1', 'Block1_Zone2'] of office.idf have thermal comfort (Fanger)")
    assert 'What a study gives' in message
    assert said(_stand_in(), max_wind_speed=[5, 10]) == []
    assert said(_stand_in(thermostats=False), heating_setpoint_minimum=[18, 20]) == []


def _model(tmp_path, setpoint_type='pmv'):
    """The sample model with the ACCIS in mixed mode: with ``setpoint_type='pmv'``, its zones have the thermal comfort
    thermostats of the VRF systems of accim."""
    from accim.sim.accis import add_accis_to_idf, load_idf

    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    idf = load_idf(tmp_path / 'model.idf')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(idf, script_type='vrf_mm', supply_air_temp_input_method='temperature difference',
                         output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                         setpoint_type=setpoint_type, verbose=False)
    return idf


def _snapshot(idf):
    """The values of all the objects of a model."""
    return [list(obj.fieldvalues) for objects in idf.idfobjects.values() for obj in objects]


def _options(idf):
    from accim.sim.ems.inputs import input_programs, read_inputs

    return {zone: {name: value for name, value in read_inputs(program).items()
                   if name in ('HVACoffVent', 'MixedModeCtrl')}
            for zone, program in input_programs(idf).items()}


@needs_idd
def test_the_modifiers_refuse_the_options_in_the_zones_with_fanger_thermostats(tmp_path):
    idf = _model(tmp_path)
    before = _snapshot(idf)
    for modify, value, argument in ((param_accis.modify_HVACoffVent, 1, HVAC_OFF),
                                    (param_accis.modify_HVACoffVent, True, HVAC_OFF),
                                    (parameters.HVACOffWithWindowsOpen().modify, 1, HVAC_OFF),
                                    (param_accis.modify_MixedModeCtrl, 1, CONTROL),
                                    (param_accis.modify_MixedModeCtrl, 'rule', CONTROL),
                                    (parameters.MixedModeControl().modify, 1.0, CONTROL)):
        with pytest.raises(ValueError, match=rf'^{argument} {REFUSED}'):
            modify(idf, value)
        # Before anything changes
        assert _snapshot(idf) == before
    # What takes the options away is not refused
    param_accis.modify_HVACoffVent(idf, 0)
    param_accis.modify_MixedModeCtrl(idf, 0)
    assert _snapshot(idf) == before
    assert _options(idf) == {zone: {} for zone in ZONES}

    # With the setpoint temperatures of the ACCIS in control of the zones, both are taken, as before
    (tmp_path / 'temperature').mkdir()
    idf = _model(tmp_path / 'temperature', setpoint_type='temperature')
    param_accis.modify_HVACoffVent(idf, 1)
    param_accis.modify_MixedModeCtrl(idf, 1)
    assert _options(idf) == {zone: {'HVACoffVent': 1, 'MixedModeCtrl': 1} for zone in ZONES}


@needs_idd
@pytest.mark.parametrize('parameters_type', ['accim predefined model', 'accim custom model'])
def test_a_study_finds_it_when_its_parameters_are_set(tmp_path, monkeypatch, parameters_type):
    monkeypatch.chdir(tmp_path)
    idf = _model(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        simulation = ParametricSimulation(buildings=[idf], epws=['Test.epw'], parameters_type=parameters_type,
                                          output_frequencies=['hourly'], bypass_add_accis=True, verbose=False)
    before = _snapshot(idf)
    for given, arguments in (({HVAC_OFF: [0, 1]}, HVAC_OFF),
                             ({CONTROL: [0, 1]}, CONTROL),
                             ({HVAC_OFF: [1], CONTROL: [1]}, f'{HVAC_OFF} and {CONTROL}')):
        with pytest.raises(ValueError, match=rf'^{arguments} {REFUSED}'):
            simulation.set_parameters(accis_params_dict=dict(given))
        # ... before the model gets anything (the baseline of the custom model, for instance)
        assert _snapshot(idf) == before
    # A study that only takes the options away, or that does not have these parameters, is not refused
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        simulation.set_parameters(accis_params_dict={HVAC_OFF: [0], CONTROL: [0], 'heating_setpoint_minimum': [18, 19]})
    assert [parameter.value_descriptors[0].name for parameter in simulation.parameters_list] == [
        HVAC_OFF, CONTROL, 'heating_setpoint_minimum']


@needs_idd
def test_every_model_of_a_study_is_looked_at_before_the_first_one_changes(tmp_path, monkeypatch):
    # parameters_type 'apmv setpoints' applies the setpoints to the models of the study, one after the other: a model
    # of the ACCIS with the option in the second place was refused after the first one had got its setpoints (the
    # fifth review of 2026-12-26)
    from accim.sim import apmv
    from accim.sim.accis import load_idf, modify_accis

    monkeypatch.chdir(tmp_path)
    (tmp_path / 'first').mkdir()
    shutil.copy(SAMPLE_IDF, tmp_path / 'first' / 'plain.idf')
    first = load_idf(tmp_path / 'first' / 'plain.idf')
    (tmp_path / 'second').mkdir()
    second = _model(tmp_path / 'second', setpoint_type='temperature')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.add_vrf_system(first, verbose=False)
        modify_accis(second, hvac_mode=2, ventilation_control=2, hvac_off_with_windows_open=True)
    before = _snapshot(first), _snapshot(second)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        with pytest.raises(ValueError, match=r'^The model model.idf has hvac_off_with_windows_open \(the zones '
                                             r'.* thermostats of the setpoints based on the PMV control'):
            ParametricSimulation(buildings=[first, second], epws=['Test.epw'], parameters_type='apmv setpoints',
                                 output_frequencies=['hourly'], verbose=False)
    assert (_snapshot(first), _snapshot(second)) == before


def test_a_study_without_models_takes_the_parameters():
    # The plans of a study are made without its models too (buildings=None): nothing is looked at then
    simulation = ParametricSimulation(buildings=None, epws=['Test.epw'], parameters_type='accim predefined model',
                                      bypass_add_accis=True)
    simulation.set_parameters(accis_params_dict={HVAC_OFF: [0, 1], CONTROL: [1, 2]})
    assert [parameter.value_descriptors[0].name for parameter in simulation.parameters_list] == [HVAC_OFF, CONTROL]
