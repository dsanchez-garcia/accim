"""Tests for the arguments and prompts of AddAccis (addAccis in accim 0.x).

- supply_air_temp_input_method is only used by the VRF systems, but before, with script_type 'ex_ac' or
  'ex_mm', addAccis asked for all the arguments of the first stage when it was not given, and used
  the answers instead of the arguments of the call.
- When the setpoint accuracy (setpoint_accuracy) was left empty in the prompts, it was 100, while the
  default of the function is 10000.
- The prompts of the arguments of the output IDFs replaced name_suffix, verbose and confirm
  with their defaults.
"""
import builtins
from decimal import Decimal

import numpy as np
import pytest

from accim.sim import accis, prompts
from accim.sim.arguments import as_numbers
from accim.sim.generation import GenerationArguments

FIRST_STAGE_ARGS_WITHOUT_SUPPLY_AIR = dict(
    output_type='standard',
    output_frequencies=['hourly'],
    keep_existing_outputs=False,
    setpoint_type='temp',
)


#: Those that the output IDFs need: without one of them, AddAccis asks for all their arguments
GENERATION_ARGS = dict(comfort_standard=[1], category=[2], comfort_mode=[3], hvac_mode=[2], ventilation_control=[2])


class _ReachedLoadIdf(Exception):
    """Raised by the load_idf stub: AddAccis validated its arguments and started reading the IDFs."""


def _stub_load_idf(path, energyplus_version='auto'):
    raise _ReachedLoadIdf(energyplus_version)


def _no_prompts(prompt=''):
    raise AssertionError(f'Unexpected prompt: {prompt}')


@pytest.mark.parametrize('script_type', ['ex_ac', 'ex_mm'])
def test_existing_hvac_does_not_need_supply_air_temp_input_method(monkeypatch, script_type):
    monkeypatch.setattr(accis, 'load_idf', _stub_load_idf)
    monkeypatch.setattr(builtins, 'input', _no_prompts)

    with pytest.raises(_ReachedLoadIdf):
        accis.AddAccis(idfs=['model.idf'], script_type=script_type, verbose=False,
                       **FIRST_STAGE_ARGS_WITHOUT_SUPPLY_AIR)


def test_vrf_system_still_asks_for_supply_air_temp_input_method(monkeypatch):
    monkeypatch.setattr(accis, 'load_idf', _stub_load_idf)
    monkeypatch.setattr(builtins, 'input', _no_prompts)

    with pytest.raises(AssertionError, match='Enter the ScriptType'):
        accis.AddAccis(idfs=['model.idf'], script_type='vrf_ac', **FIRST_STAGE_ARGS_WITHOUT_SUPPLY_AIR)


@pytest.mark.parametrize('arguments, message', [
    (dict(script_type='vrf', supply_air_temp_input_method='temperature difference'), 'is not a valid script_type'),
    (dict(script_type='vrf_ac', supply_air_temp_input_method='difference'),
     'is not a valid supply_air_temp_input_method'),
])
def test_invalid_arguments_are_rejected_before_reading_the_idfs(monkeypatch, arguments, message):
    monkeypatch.setattr(accis, 'load_idf', _stub_load_idf)

    with pytest.raises(ValueError, match=message):
        accis.AddAccis(idfs=['model.idf'], verbose=False, **arguments, **FIRST_STAGE_ARGS_WITHOUT_SUPPLY_AIR)


@pytest.mark.parametrize('arguments, message', [
    (dict(min_opening_factor=[0]), r'min_opening_factor must be a number, not \[0\]\.'),
    (dict(custom_slope=[0.3]), r'custom_slope must be a number, not \[0\.3\]\.'),
    (dict(setpoint_accuracy='high'), "setpoint_accuracy must be a number, not 'high'"),
    (dict(setpoint_accuracy=0), 'setpoint_accuracy must be a number greater than 0, not 0'),
    (dict(setpoint_accuracy=1e8), r'setpoint_accuracy must be 10000000 at most, not 100000000\.0: the EMS rounds'),
    (dict(setpoint_tolerance_start=None), 'setpoint_tolerance_start must be a number, not None'),
    (dict(custom_intercept=np.array([17.8])), r'custom_intercept must be a number, not array\(\[17\.8\]\)'),
    (dict(min_opening_factor=1.5), r'min_opening_factor must be between 0 and 1, not 1\.5'),
    (dict(opening_factor_max_temp_diff=1),
     r'opening_factor_max_temp_diff \(1\) must be above opening_factor_min_temp_diff \(1\)\.'),
    (dict(vrf_eer=[3]), r'vrf_eer must be a number, not \[3\]'),
    (dict(vrf_cop='good'), "vrf_cop must be a number, not 'good'"),
    (dict(zone_arguments={'Z1': dict(custom_slope='steep')}),
     r"custom_slope must be a number \(zone 'Z1'\), not 'steep'"),
])
def test_the_numbers_of_the_ems_programs_are_checked_before_reading_the_idfs(monkeypatch, arguments, message):
    """accim wrote them as they were given, and EnergyPlus stopped: with 'set MultiplierVOF = [0]', and with a division
    by zero if the two differences of the temperatures of the opening factor are the same, or the accuracy is 0."""
    monkeypatch.setattr(accis, 'load_idf', _stub_load_idf)

    with pytest.raises(ValueError, match=message):
        accis.AddAccis(idfs=['model.idf'], script_type='vrf_mm', supply_air_temp_input_method='temperature difference',
                       verbose=False, **GENERATION_ARGS, **arguments, **FIRST_STAGE_ARGS_WITHOUT_SUPPLY_AIR)


@pytest.mark.parametrize('arguments', [
    # The windows do not open in full air-conditioning, and the existing HVAC systems are not VRF systems: these
    # arguments are not used
    dict(script_type='vrf_ac', min_opening_factor=None, opening_factor_max_temp_diff=1, **GENERATION_ARGS),
    dict(script_type='ex_mm', vrf_eer=None, vrf_cop='good', **GENERATION_ARGS),
    # The text of a number, a Decimal and the numbers of numpy
    dict(script_type='vrf_mm', min_opening_factor='0.25', custom_slope=np.float64(0.3), setpoint_accuracy=np.int64(2),
         custom_intercept=Decimal('17.8'), custom_cooling_offset=np.array(3.5), vrf_eer='3', **GENERATION_ARGS),
    dict(script_type='vrf_mm', min_opening_factor=0, opening_factor_min_temp_diff=0, opening_factor_max_temp_diff=1,
         setpoint_accuracy=10000000, **GENERATION_ARGS),
    # The prompts ask for all the arguments of the output IDFs if one of those that they need is missing
    dict(script_type='vrf_mm', min_opening_factor=None, setpoint_accuracy=None,
         **{**GENERATION_ARGS, 'ventilation_control': None}),
])
def test_the_numbers_that_the_ems_programs_can_have_are_taken(monkeypatch, arguments):
    monkeypatch.setattr(accis, 'load_idf', _stub_load_idf)

    with pytest.raises(_ReachedLoadIdf):
        accis.AddAccis(idfs=['model.idf'], supply_air_temp_input_method='temperature difference', verbose=False,
                       **arguments, **FIRST_STAGE_ARGS_WITHOUT_SUPPLY_AIR)


def test_as_numbers():
    given = dict(a=1, b=0.5, c='100', d=' 0.30 ', e=Decimal('0.3'), f=np.array(0.3), g=np.float32(0.5), h=np.int64(7))
    numbers = as_numbers(given)
    assert numbers == dict(a=1, b=0.5, c=100, d=0.3, e=0.3, f=0.3, g=0.5, h=7)
    # What accim writes in the EMS programs, which EnergyPlus reads
    assert [str(number) for number in numbers.values()] == ['1', '0.5', '100', '0.3', '0.3', '0.3', '0.5', '7']
    for value in ([0.3], (0.3,), {0.3}, {'x': 1}, np.array([0.3]), np.array('x'), None, True, 'x', '', '1,5', 'nan',
                  float('inf'), Decimal('NaN'), 1j):
        with pytest.raises(ValueError, match='x must be a number'):
            as_numbers(dict(x=value))
        with pytest.raises(ValueError, match=r"x must be a number \(zone 'Z 1'\), not "):
            as_numbers(dict(x=value), 'Z 1')


@pytest.mark.parametrize('script_type', ['ex_ac', 'ex_mm'])
def test_the_setpoints_based_on_the_pmv_need_the_vrf_systems_of_accim(monkeypatch, script_type):
    # Before, the output IDF was named after the PMV ('[CS_PMV[...'), but kept the temperature thermostats of the
    # model, with the setpoints of the default inputs of the EMS: only the VRF systems get the Fanger thermostats
    monkeypatch.setattr(accis, 'load_idf', _stub_load_idf)
    arguments = dict(FIRST_STAGE_ARGS_WITHOUT_SUPPLY_AIR, setpoint_type='pmv')

    with pytest.raises(ValueError, match=rf"setpoint_type='pmv' needs the VRF systems of accim .*not '{script_type}'"):
        accis.AddAccis(idfs=['model.idf'], script_type=script_type, verbose=False, **arguments)


def test_input_files_skip_the_output_idfs(tmp_path, monkeypatch):
    for name in ['b.idf', 'a.idf', 'a[CS_INT EN16798[NS_X.idf', 'a_pymod.idf', 'notes.txt']:
        (tmp_path / name).write_text('')
    monkeypatch.chdir(tmp_path)

    assert accis._input_files(None) == ['a.idf', 'b.idf']
    assert accis._input_files('b.idf') == ['b.idf']
    with pytest.raises(FileNotFoundError):
        accis._input_files(['notes.txt'])


def _scripted_answers(prompts_seen):
    def scripted_input(prompt=''):
        prompts_seen.append(prompt)
        if 'Comfort Standard numbers' in prompt:
            return '1'
        if prompt == '):':
            return '1'  # category
        if 'Comfort Mode numbers' in prompt:
            return '3'
        if 'Are you sure' in prompt:
            return 'y'
        return ''  # the defaults
    return scripted_input


def test_setpoint_accuracy_left_empty_in_the_prompts_is_10000():
    prompts_seen = []

    args = prompts.ask_generation_arguments('vrf_ac', ask=_scripted_answers(prompts_seen))

    assert args['setpoint_accuracy'] == 10000
    assert any('if omitted will be 10000' in p for p in prompts_seen)
    assert (args['comfort_standard'], args['category'], args['comfort_mode']) == ([1], [1], [3.0])
    assert args['setpoint_tolerance_start'] == args['setpoint_tolerance_end'] == args['setpoint_tolerance_step'] == 0.1
    # Fully air-conditioned: no natural ventilation
    assert args['hvac_mode'] == [0]


def test_the_prompts_keep_the_name_suffix_of_the_call(monkeypatch):
    monkeypatch.setattr(builtins, 'input', _scripted_answers([]))

    generation = accis.AddAccis._generation_arguments(
        'vrf_ac', comfort_standard=None, category=None, category_cooling_offset=0, category_heating_offset=0, comfort_mode=None, setpoint_accuracy=10000,
        custom_cooling_upper_limit=0, custom_cooling_lower_limit=0, custom_heating_upper_limit=0, custom_heating_lower_limit=0, custom_slope=0,
        custom_intercept=0, custom_cooling_offset=0, custom_heating_offset=0, cooling_season_start=121, cooling_season_end=274,
        hvac_mode=None, ventilation_control=None, opening_factor_max_temp_diff=6, opening_factor_min_temp_diff=1, min_opening_factor=0.25,
        ventilation_setpoint_offset=[0], min_outdoor_temp_offset=[50], max_wind_speed=[50], setpoint_tolerance_start=0.1, setpoint_tolerance_end=0.1,
        setpoint_tolerance_step=0.1, name_suffix='suffix')

    assert isinstance(generation, GenerationArguments)
    assert generation.name_suffix == 'suffix'
    assert (generation.comfort_standard, generation.category, generation.comfort_mode) == ([1], [1], [3.0])


def test_arguments_are_also_available_with_the_names_of_accim_0x():
    arguments = accis._Arguments(script_type='vrf_ac', comfort_standard=[1])

    with pytest.warns(DeprecationWarning, match="arguments\\['ScriptType'\\] is deprecated"):
        assert arguments['ScriptType'] == 'vrf_ac'
    with pytest.raises(KeyError):
        arguments['NotAnArgument']
