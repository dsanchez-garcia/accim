"""Tests of the ventilation control of the parametric studies that do not vary it (since 2026-12-31): in mixed mode, the
automatic opening of the windows (4), the default of ``AddAccis`` and of ``modify_accis``
(``tests/core/test_default_ventilation_control.py``). And of the ventilation that a study of the HVAC modes gives to the
zones of a model with the ACCIS, that of ``modify_accis`` (since 2027-01-01)."""
import shutil
import warnings
from pathlib import Path

import pytest

from accim.energyplus import idd_path
from accim.parametric_and_optimisation.funcs_for_besos import param_accis
from accim.parametric_and_optimisation.main import AccimPredefModelsParamSim, ParametricSimulation
from accim.parametric_and_optimisation.params_dicts import study_modifier
from accim.sim.ems import auto_opening as ao
from accim.sim.ems.inputs import input_programs, input_values, read_inputs, set_inputs
from accim.sim.ems.own_names import trial_copy
from accim.sim.generation import NO_VENTILATION

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'jupyter_notebooks' / 'parametric_and_optimisation_examples'
              / 'OSM_TestResidentialUnit_v01_onlygeometry_SchNatVent_v2520.idf')

pytestmark = pytest.mark.skipif(not (Path(idd_path('25.2')).exists() and SAMPLE_IDF.exists()),
                                reason='needs EnergyPlus 25.2 and the sample IDF of the repository')
SET = dict(set_cooling_setpoint=27.0, set_heating_setpoint=21.0, method='bisection')


@pytest.fixture
def building(tmp_path, monkeypatch):
    from besos.eppy_funcs import get_building

    monkeypatch.chdir(tmp_path)
    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    return get_building(str(tmp_path / 'model.idf'))


def _controls(building):
    found = {(values['HVACmode'], values['VentCtrl'])
             for values in (read_inputs(program) for program in input_programs(building).values())}
    zones = {zone for zone in input_programs(building)
             if building.getobject('EnergyManagementSystem:Program', f'{ao.OPENING_PREFIX}{zone}') is not None}
    assert zones == set(ao.zones_with_automatic_opening(building))
    return found


def _programs(building):
    return {str(program.Name): [str(line).strip() for line in program.fieldvalues[2:]]
            for program in building.idfobjects['EnergyManagementSystem:Program']}


def _in_mixed_mode(building, **arguments):
    """Give the model the ACCIS, and the arguments of a call to modify_accis if there are some."""
    from accim.sim.accis import add_accis_to_idf, modify_accis

    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(building, script_type='vrf_mm', supply_air_temp_input_method='temperature difference',
                         output_type='simplified', output_frequencies=['hourly'], keep_existing_outputs=True,
                         setpoint_type='temperature', verbose=False)
        if arguments:
            modify_accis(building, **arguments)


def _applied(building, values):
    """A copy of the model with some parameters of a study, one after the other, as its simulations have them."""
    simulated = trial_copy(building)
    for name, value in values.items():
        study_modifier(name)(simulated, value)
    return simulated


def _study(building, parameters_type, script_type='vrf_mm', **given):
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        return ParametricSimulation(building=building, parameters_type=parameters_type, epws=['Seville.epw'],
                                    output_type='simplified', script_type=script_type, verbose=False, **given)


@pytest.mark.parametrize('parameters_type, given', [
    ('accim custom model', {}), ('accim predefined model', {}), ('set setpoints', dict(setpoints_arguments=SET)),
], ids=['custom', 'predefined', 'set'])
def test_the_windows_of_a_study_open_only_as_much_as_the_zones_need(building, parameters_type, given):
    _study(building, parameters_type, **given)
    assert _controls(building) == {(2, 4)}
    programs = _programs(building)
    if parameters_type == 'set setpoints':
        # The hook that comes after them has the ventilation setpoint of the automatic opening
        from accim.sim.ems.hook_setpoints import ventilation_program_lines

        assert all(programs[f'ApplyHookVST_{zone}'] == ventilation_program_lines(zone, automatic=True)
                   for zone in input_programs(building))


def test_a_model_with_a_sensor_with_one_of_the_names_of_the_automatic_opening(building):
    # The default needs it (review of 2026-12-31): the study says so before it changes the model, so that the next one,
    # with another name, does not take it for a model that already had the ACCIS, with its control 0
    zone = 'Floor_1_Residential_Living_Occupants'
    sensor = building.newidfobject('EnergyManagementSystem:Sensor', Name=f'{zone}_HeatOut'.upper(),
                                   OutputVariable_or_OutputMeter_Index_Key_Name='*',
                                   OutputVariable_or_OutputMeter_Name='Site Outdoor Air Relative Humidity')
    with pytest.raises(ValueError, match=r'(?s)EMS objects of its own with the names of those of accim: the sensor '
                                         rf'(?i:{zone}_HeatOut).*The model has not changed'):
        _study(building, 'accim predefined model')
    assert not input_programs(building) and len(building.idfobjects['EnergyManagementSystem:Sensor']) == 1
    sensor.Name = 'Own_Humidity'
    _study(building, 'accim predefined model')
    assert _controls(building) == {(2, 4)}


def test_in_full_air_conditioning_there_is_nothing_to_open(building):
    _study(building, 'accim custom model', script_type='vrf_ac')
    assert _controls(building) == {(2, 0)}


def test_the_baseline_of_the_custom_model(building):
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        AccimPredefModelsParamSim(buildings=[building], epws=['Seville.epw'], output_type='simplified',
                                  script_type='vrf_mm')
    assert _controls(building) == {(2, 4)}


def test_a_model_with_the_accis_keeps_its_own(building):
    _in_mixed_mode(building, hvac_mode=2, ventilation_control=0)
    _study(building, 'accim custom model')
    assert _controls(building) == {(2, 0)}


def test_the_simulations_in_mixed_mode_of_a_model_in_natural_ventilation(building):
    # Found by the review of 2026-12-31: they had the 0 of the model, and those of the same study on the model without the
    # ACCIS had the 4. Since 2027-01-01 they have the 4 too, and a warning names the zones
    from accim.sim.accis import modify_accis

    _in_mixed_mode(building, hvac_mode=1)
    study = _study(building, 'accim predefined model')

    def said(**parameters):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            study.set_parameters(accis_params_dict=parameters)
        return [str(item.message) for item in caught if 'open in full' in str(item.message)]

    [message] = said(hvac_mode=[1, 2])
    assert all(zone in message for zone in input_programs(building)) and 'modify_accis(building, hvac_mode=2)' in message
    assert 'and get that of mixed mode, 4' in message
    assert not said(hvac_mode=[0, 1]) and not said(hvac_mode=[1, 2], ventilation_control=[0])
    assert _controls(_applied(building, {'hvac_mode': 2})) == {(2, 4)}
    # With the value of the message, they have the 0
    assert _controls(_applied(building, {'hvac_mode': 2, 'ventilation_control': 0})) == {(2, 0)}
    # The call of the message gives them the default too, and natural ventilation still has its own
    with pytest.warns(UserWarning, match='the automatic opening'):
        modify_accis(building, hvac_mode=2)
    assert _controls(building) == {(2, 4)} and not said(hvac_mode=[1, 2])
    param_accis.modify_HVACmode(building, 1)
    assert _controls(building) == {(1, 0)}


def test_the_models_of_add_accis_to_idf_keep_their_ventilation_in_a_study_of_the_hvac_modes(building):
    # They are in mixed mode already, with the ventilation control 0 and 7 K and 6 m/s: what a model has is what its
    # user chose (2026-12-29). A warning says how to have the default
    _in_mixed_mode(building)
    before = [read_inputs(program) for program in input_programs(building).values()]
    study = _study(building, 'accim predefined model')
    with pytest.warns(UserWarning, match='simulations of this study with hvac_mode 2 keep it: their windows open in '
                                         'full'):
        study.set_parameters(accis_params_dict={'hvac_mode': [0, 1, 2]})
    for mode in (0, 1, 2):
        simulated = _applied(building, {'hvac_mode': mode})
        assert [read_inputs(program) for program in input_programs(simulated).values()] == [
            {**values, 'HVACmode': mode} for values in before]


def _without_ventilation(building):
    """An output IDF of AddAccis in full air conditioning: nobody gives it its values of the ventilation, which its
    windows, always closed, do not use."""
    _in_mixed_mode(building, comfort_standard=2, category=80, comfort_mode=3, hvac_mode=0, setpoint_tolerance=0.2)
    for program in input_programs(building).values():
        set_inputs(program, input_values(NO_VENTILATION))


@pytest.mark.parametrize('model', [0, 1, 2, 'given'])
def test_the_hvac_modes_of_a_study_have_the_ventilation_of_modify_accis(building, model):
    # Until 2027-01-01, the simulations in natural ventilation and in mixed mode of an output IDF in full air
    # conditioning had 7 K and 6 m/s, which nobody gave, and the second ones the ventilation control 0
    from accim.sim.accis import modify_accis

    if model == 0:
        _without_ventilation(building)
    else:
        given = dict(max_wind_speed=6, min_outdoor_temp_offset=7) if model == 'given' else {}
        _in_mixed_mode(building, comfort_standard=2, category=80, comfort_mode=3,
                       hvac_mode=0 if model == 'given' else model, setpoint_tolerance=0.2, **given)
    for mode in (1, 2):
        expected = trial_copy(building)
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            modify_accis(expected, hvac_mode=mode)
        simulated = _applied(building, {'hvac_mode': mode})
        assert _programs(simulated) == _programs(expected)
        # (natural ventilation has no automatic opening, which is the default of mixed mode)
        assert _controls(simulated) == {(mode, 4 if mode == 2 else 0)}
        limits = (7, 6) if model == 'given' else (50, 50)
        assert {(values['MinOToffset'], values['MaxWindSpeed'])
                for values in map(read_inputs, input_programs(simulated).values())} == {limits}
    # Those in full air conditioning are the model, whose windows are closed
    before = {zone: read_inputs(program) for zone, program in input_programs(building).items()}
    simulated = _applied(building, {'hvac_mode': 0})
    assert {zone: read_inputs(program) for zone, program in input_programs(simulated).items()} == {
        zone: {**values, 'HVACmode': 0} for zone, values in before.items()}


def test_the_order_of_the_hvac_mode_and_of_the_ventilation_changes_nothing(building):
    # What the study gives is not replaced by what the HVAC mode gives to the zones that have nothing given, whichever
    # comes first, and the values of a model without ventilation are not taken for those of the study
    _without_ventilation(building)
    names = {'ventilation_control': 'VentCtrl', 'ventilation_setpoint_offset': 'VSToffset',
             'min_outdoor_temp_offset': 'MinOToffset', 'max_wind_speed': 'MaxWindSpeed'}
    defaults = {'ventilation_setpoint_offset': 0, 'min_outdoor_temp_offset': 50, 'max_wind_speed': 50}
    for mode, given in ((1, {'ventilation_control': 1}), (1, {'max_wind_speed': 6}), (2, {'ventilation_control': 0}),
                        (2, {'ventilation_control': 2, 'min_outdoor_temp_offset': 7, 'max_wind_speed': 6}),
                        (2, {'ventilation_setpoint_offset': 1.5}), (0, {'max_wind_speed': 10})):
        first = _applied(building, {'hvac_mode': mode, **given})
        last = _applied(building, {**given, 'hvac_mode': mode})
        assert _programs(first) == _programs(last)
        expected = {**(defaults if mode else NO_VENTILATION), 'ventilation_control': 4 if mode == 2 else 0, **given}
        for values in map(read_inputs, input_programs(last).values()):
            assert {name: values[variable] for name, variable in names.items()} == expected


def test_a_study_of_the_opening_factor_without_a_window_that_uses_it(building):
    study = _study(building, 'accim predefined model')
    factor = {'opening_factor_max_temp_diff': [5, 10], 'min_opening_factor': [0.1, 0.2]}

    def said(**parameters):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            study.set_parameters(accis_params_dict={**factor, **parameters})
        return [str(item.message) for item in caught if 'change nothing' in str(item.message)]

    [message] = said()
    assert "['opening_factor_max_temp_diff', 'min_opening_factor']" in message and 'ventilation_control=2' in message
    assert len(said(hvac_mode=[0, 2], ventilation_control=[0, 1, 4])) == 1
    assert said(ventilation_control=[2]) == said(ventilation_control=[3, 4]) == said(hvac_mode=[1, 2]) == []
    param_accis.modify_VentCtrl(building, 3)
    assert said() == []


def test_a_study_of_the_hvac_modes_does_not_need_the_ventilation_control(building):
    study = _study(building, 'accim predefined model')
    # Natural ventilation has no automatic opening: its simulations have ventilation control 0. (Until 2026-12-31, a
    # model with 4 needed the two parameters)
    study.set_parameters(accis_params_dict={'hvac_mode': [0, 1, 2]})
    for mode, expected in ((2, (2, 4)), (0, (0, 4)), (1, (1, 0)), (2, (2, 4))):
        param_accis.modify_HVACmode(building, mode)
        assert _controls(building) == {expected}
        # (with HVAC mode 0 the windows do not open, and the programs are those that the model had)
        assert ao.has_automatic_opening(building) == (expected[1] == 4)
    # A zone with another ventilation control of mixed mode is told before any simulation, as before
    param_accis.modify_VentCtrl(building, 2)
    with pytest.raises(ValueError, match='hvac_mode'):
        study.set_parameters(accis_params_dict={'hvac_mode': [1, 2]})
    param_accis.modify_VentCtrl(building, 1)
    param_accis.modify_HVACmode(building, 1)
    assert _controls(building) == {(1, 1)}
