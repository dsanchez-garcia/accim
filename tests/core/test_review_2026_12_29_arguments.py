"""Tests of the small defects of the code that the reading of the user guide against it found on 2026-12-29: arguments
that accim took and that gave nothing, or stopped EnergyPlus, and results that said nothing of what was missing."""
import shutil
import subprocess
import warnings
from pathlib import Path

import pandas as pd
import pytest

from accim.data.morphing import morph_epws
from accim.run import run
from accim.sim import accis, prompts
from accim.sim.arguments import CustomRegime, check_outdoor_limits
from accim.sim.generation import (
    GenerationArguments,
    check_combinations,
    check_name_suffix,
    combinations,
    generates_output_idf,
)
from accim.utils import outputs, verification

from .test_imac_r import SAMPLE_IDF, _output_idf, needs_idd


@pytest.mark.parametrize('comfort_standard, comfort_mode', [(1, 3), (1, 0), (22, 0)])
def test_category_0_gives_no_output_idf(comfort_standard, comfort_mode):
    # accim took it with EN 16798-1 and ISO 7730, and EnergyPlus stopped: no program had a branch for it
    assert not generates_output_idf(comfort_standard, 0, comfort_mode)
    assert generates_output_idf(comfort_standard, 1, comfort_mode)
    args = GenerationArguments(comfort_standard=[comfort_standard], category=[0], comfort_mode=[comfort_mode],
                               hvac_mode=[0])
    with pytest.raises(ValueError, match=r'has the categories \[1, 2, 3\]'):
        check_combinations(args, combinations(args))


@pytest.mark.parametrize('name, value', [('max_wind_speed', [5, -1]), ('min_outdoor_temp_offset', [-1.5])])
def test_the_limits_of_the_outdoor_air_are_not_negative(name, value):
    arguments = dict(comfort_standard=[2], category=[80], comfort_mode=[3], hvac_mode=[2], ventilation_control=[0])
    with pytest.raises(ValueError, match=f'{name} must be 0 or more, not {value[-1]}'):
        GenerationArguments(**arguments, **{name: value})
    with pytest.raises(ValueError, match=rf"{name} must be 0 or more \(zone 'Block1_Zone1'\), not {value[-1]}"):
        check_outdoor_limits({name: value[-1]}, 'Block1_Zone1')
    assert getattr(GenerationArguments(**arguments, **{name: [0, 7]}), name) == [0, 7]
    check_outdoor_limits({'max_wind_speed': None})


def test_the_files_of_idfs_that_are_left_out_are_told(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for name in ('house.idf', 'HOUSE2.IDF', 'house[CS_2.idf', 'house_pymod.idf', 'notes.txt'):
        (tmp_path / name).write_text('')
    with pytest.warns(UserWarning, match='left out') as record:
        assert accis._input_files(['house.idf', 'house[CS_2.idf', 'notes.txt']) == ['house.idf']
    assert "['house[CS_2.idf', 'notes.txt'] of idfs" in str(record[0].message)
    with pytest.raises(FileNotFoundError, match=r"No idf files were found\..*\['house_pymod\.idf'\] of idfs"):
        accis._input_files('house_pymod.idf')
    with warnings.catch_warnings():
        # Those of the working folder that are not input IDFs are not of the call
        warnings.simplefilter('error')
        assert sorted(accis._input_files(None)) == ['HOUSE2.IDF', 'house.idf']


def test_the_prompts_keep_the_arguments_of_the_call_that_they_do_not_ask():
    answers = {'Enter the Comfort Standard numbers': '99', '):': '80', 'Enter the Comfort Mode numbers': '3',
               'm coefficient': '0.3', 'n coefficient': '18', 'Enter the HVAC Mode numbers': '1',
               'Enter the Ventilation Control numbers': '0', 'Are you sure': 'y'}

    def ask(question):
        for text in ('m coefficient', 'n coefficient', 'Enter the Comfort Standard numbers',
                     'Enter the Comfort Mode numbers', 'Enter the HVAC Mode numbers',
                     'Enter the Ventilation Control numbers', 'Are you sure'):
            if text in question:
                return answers[text]
        if 'applicability' in question or 'offset from neutral' in question:
            return '0'
        return '80' if question.strip() == '):' else ''

    given = dict(cooling_season_start='01/06', cooling_season_end=250, min_opening_factor=0.5,
                 opening_factor_max_temp_diff=8, opening_factor_min_temp_diff=None, custom_slope=0.5,
                 max_wind_speed=[3])

    args = prompts.ask_generation_arguments('vrf_mm', ask=ask, given=given)

    # The regimes of the custom model read the cooling season, and natural ventilation the opening factors
    assert (args['cooling_season_start'], args['cooling_season_end']) == ('01/06', 250)
    assert (args['min_opening_factor'], args['opening_factor_max_temp_diff']) == (0.5, 8)
    assert args['opening_factor_min_temp_diff'] == 1  # Not given: the default, as always
    # What is asked has the answers
    assert (args['custom_slope'], args['max_wind_speed']) == (0.3, [50])
    assert GenerationArguments(**args).cooling_season_start == 152
    # Without the arguments of the call, those of before
    args = prompts.ask_generation_arguments('vrf_mm', ask=ask)
    assert (args['cooling_season_start'], args['min_opening_factor']) == (121, 0.25)


def test_run_ep_refuses_the_idfs_of_another_version_than_the_one_given(tmp_path, monkeypatch):
    # It read them with the IDD of the version given and simulated them with their own
    monkeypatch.chdir(tmp_path)
    for name, version in (('a[CS_2.idf', '26.2'), ('b[CS_2.idf', '25.1')):
        (tmp_path / name).write_text(f'Version,\n    {version};\n')
    (tmp_path / 'Seville.epw').write_text('')
    with pytest.raises(ValueError, match=r"energyplus_version='25\.1'.*EnergyPlus 26\.2: \['a\[CS_2\.idf'\]"):
        run.run_ep(energyplus_version='25.1', confirm=False)
    run._check_version_of_idfs(['b[CS_2.idf'], '25.1')


def test_the_table_of_the_verification_always_has_its_columns(monkeypatch):
    monkeypatch.setattr(verification, 'read_eso_using_readvarseso',
                        lambda **kwargs: {'data': {'Hourly': pd.DataFrame()}})
    with pytest.warns(UserWarning, match='No simulation output data'):
        table = verification.verify_accim_simulation('model.eso', 'model.idf')
    assert list(table['check']) == [] and list(table.attrs['setpoints_not_met'].columns) == list(table.columns)
    assert table.attrs['compared'] is False


def test_the_messages_of_the_outputs_are_in_english(tmp_path):
    with pytest.raises(FileNotFoundError, match='The ESO file does not exist: '):
        outputs.read_eso_using_readvarseso(str(tmp_path / 'none.eso'))


def test_a_morphing_that_writes_nothing_is_told(tmp_path, monkeypatch):
    # The tool ended with the exit code 0, and morph_epws returned an empty list
    monkeypatch.chdir(tmp_path)
    for name in ('Seville.epw', 'Granada.epw'):
        (tmp_path / name).write_text(name)

    def fake_java(command, **kwargs):
        if Path(command[4]).name == 'Seville.epw':
            Path(command[8], 'generated_ssp245_2050.epw').write_text('future')
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, 'run', fake_java)
    with pytest.warns(UserWarning, match=r'wrote no EPW file of a scenario for Granada\.epw: look'):
        written = morph_epws(fwg_path='FutureWeatherGenerator.jar', delete_morphing_files=True)
    assert [Path(path).name for path in written] == ['Seville_ssp245_2050.epw']


# What the review of the graphical interface found in the functions of accim ------------------------------------------

@pytest.mark.parametrize('suffix', ['a:b', 'a/b', 'a[b', 'a\\b', 'what?', '1*2', '<1>', '"a"', 'a|b'])
def test_the_suffix_of_the_names_has_no_character_that_a_file_cannot_have(suffix, tmp_path, monkeypatch):
    # Windows wrote 'model[...[NS_a:b.idf' inside a file 'model[...[NS_a', without an error
    with pytest.raises(ValueError, match='name_suffix: give it without'):
        check_name_suffix(suffix)
    with pytest.raises(ValueError, match='name_suffix: give it without'):
        GenerationArguments(comfort_standard=[1], category=[1], comfort_mode=[3], name_suffix=suffix)
    # Before the files are looked for
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match='name_suffix: give it without'):
        accis.AddAccis(name_suffix=suffix)


def test_the_other_suffixes_stay():
    assert [check_name_suffix(suffix) for suffix in (None, '', 'año 1_(b)', 3)] == ['', '', 'año 1_(b)', '3']


def test_a_repeated_value_gives_one_output_idf():
    arguments = dict(comfort_standard=[1, 1, 2], category=[1, 80, 80], comfort_mode=[3, 3], hvac_mode=[2, 2],
                     ventilation_control=[0, 0], max_wind_speed=[5, 5.0], ventilation_setpoint_offset=[0, 1, 0],
                     min_outdoor_temp_offset=[7, 7])
    args = GenerationArguments(**arguments)
    assert (args.comfort_standard, args.category, args.comfort_mode) == ([1, 2], [1, 80], [3])
    assert (args.hvac_mode, args.max_wind_speed, args.ventilation_setpoint_offset) == ([2], [5], [0, 1])
    # EN 16798-1 with category 1 and ASHRAE 55 with 80, each one with the two offsets of the ventilation setpoint
    assert len(list(combinations(args))) == 4


def _warnings_of_the_custom_model(folder, monkeypatch, **arguments):
    folder.mkdir()
    shutil.copy(SAMPLE_IDF, folder / 'TestModel.idf')
    monkeypatch.chdir(folder)
    values = dict(script_type='vrf_mm', supply_air_temp_input_method='temperature difference',
                  output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                  energyplus_version='auto', setpoint_type='temperature', comfort_standard=[99], category=[80],
                  comfort_mode=[3], hvac_mode=[2], ventilation_control=[0], confirm=False, verbose=False)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        accis.AddAccis(**{**values, **arguments})
    return [str(warning.message) for warning in caught if 'The custom model' in str(warning.message)]


@needs_idd
def test_the_custom_model_without_coefficients_is_told(tmp_path, monkeypatch):
    # Its setpoints were 0 °C, without a word
    [message] = _warnings_of_the_custom_model(tmp_path / 'none', monkeypatch)
    assert 'has no coefficients: with custom_slope and custom_intercept 0' in message
    zone = {'Block1:Zone1': dict(comfort_standard=99, category=80, comfort_mode=3)}
    [message] = _warnings_of_the_custom_model(tmp_path / 'zone', monkeypatch, comfort_standard=[2],
                                              zone_arguments=zone)
    assert "has no coefficients in the zones ['Block1:Zone1']" in message
    # A constant comfort temperature is a model, and the zones take the coefficients of the call
    given = dict(custom_intercept=24, custom_cooling_offset=2, custom_heating_offset=-2)
    assert not _warnings_of_the_custom_model(tmp_path / 'given', monkeypatch, comfort_standard=[2],
                                             zone_arguments=zone, **given)
    regime = CustomRegime(0.3, 18, 3, -3, 10, 30, 10, 30)
    assert not _warnings_of_the_custom_model(tmp_path / 'regimes', monkeypatch, custom_regimes=[regime])


@needs_idd
def test_modify_accis_tells_the_custom_model_without_coefficients(tmp_path, monkeypatch):
    idf = accis.load_idf(_output_idf(tmp_path / 'model', monkeypatch, (7, 1), (7, 1), 'timestep'))
    with pytest.warns(UserWarning, match=r"has no coefficients in the zones \['Block1_Zone1'\]"):
        accis.modify_accis(idf, zone_arguments={'Block1:Zone1': dict(comfort_standard=99, comfort_mode=3)})
    with warnings.catch_warnings():
        warnings.filterwarnings('error', message='The custom model')
        accis.modify_accis(idf, zone_arguments={'Block1:Zone1': dict(
            custom_slope=0.3, custom_intercept=18, custom_cooling_lower_limit=10, custom_cooling_upper_limit=30,
            custom_heating_lower_limit=10, custom_heating_upper_limit=30, custom_cooling_offset=2.5,
            custom_heating_offset=-2.5)})
        # It has them now, and the regimes have theirs
        accis.modify_accis(idf, zone_arguments={'Block1:Zone1': dict(comfort_standard=99)})
        accis.modify_accis(idf, zone_arguments={'Block1:Zone2': dict(comfort_standard=99)},
                           custom_regimes=[CustomRegime(0.3, 18, 3, -3, 10, 30, 10, 30)])


@needs_idd
def test_the_windows_of_a_zone_are_checked_before_the_models_are_read(tmp_path, monkeypatch):
    read = []
    monkeypatch.setattr(accis, 'load_idf', lambda *args, **kwargs: read.append(args))
    for own, message in ((dict(min_opening_factor=2), 'min_opening_factor must be between 0 and 1'),
                         (dict(max_wind_speed=-1), 'max_wind_speed must be 0 or more')):
        with pytest.raises(ValueError, match=message):
            _warnings_of_the_custom_model(tmp_path / next(iter(own)), monkeypatch, comfort_standard=[2],
                                          zone_arguments={'Block1:Zone1': own})
    assert not read
