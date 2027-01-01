"""Tests for the graphical user interface of accim (accim.gui).

The forms (accim.gui.forms) are tested without a display; the window (accim.gui.app) only where tkinter can open one
(the tests of the window are skipped otherwise, as on a server without a display). AddAccis runs with the arguments
of a form, to check that they are complete: the interface cannot answer the questions of the prompt.
"""
import builtins
import copy
import inspect
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from accim.energyplus import default_energyplus_folder
from accim.gui import forms
from accim.gui.forms import FormError

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
IDD_25_1 = default_energyplus_folder('25.1') / 'Energy+.idd'
needs_energyplus = pytest.mark.skipif(not (IDD_25_1.exists() and SAMPLE_IDF.exists()),
                                      reason='needs EnergyPlus 25.1 and the sample IDF of the repository')


def _form(folder, **values):
    return dict(dict(forms.ADD_ACCIS_DEFAULTS, folder=str(folder), idfs=['model.idf']), **values)


# Forms ---------------------------------------------------------------------------------------------------------------

def test_numbers_of_the_text_fields():
    assert forms.parse_numbers('1, 2 3;4', 'category') == [1, 2, 3, 4]
    values = forms.parse_numbers(' 0.1  3 ', 'comfort_mode')
    assert values == [0.1, 3] and isinstance(values[1], int)
    assert forms.parse_number('-3.5', 'offset') == -3.5
    with pytest.raises(FormError, match='category: enter at least one number'):
        forms.parse_numbers(' , ', 'category')
    with pytest.raises(FormError, match="category: 'x' is not a number"):
        forms.parse_numbers('1 x', 'category')
    with pytest.raises(FormError, match='enter whole numbers'):
        forms.parse_numbers('1.5', 'num', integers=True)


def test_arguments_of_the_default_form(tmp_path):
    arguments = forms.add_accis_arguments(_form(tmp_path))

    assert arguments == dict(
        idfs=['model.idf'], script_type='vrf_mm', supply_air_temp_input_method='temperature difference',
        output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
        make_outputs_dataframe=False, energyplus_version='auto', setpoint_type='temperature',
        add_building_averages=False, debug_ems=False, name_suffix='', confirm=True, verbose=True,
        vrf_availability_schedule='On 24/7', vrf_eer=2, vrf_cop=2.1, comfort_standard=[1], category=[3],
        comfort_mode=[3], category_cooling_offset=0, category_heating_offset=0, setpoint_accuracy=10000,
        cooling_season_start=121, cooling_season_end=274, hvac_mode=[2],
        ventilation_setpoint_offset=[0], min_outdoor_temp_offset=[50], max_wind_speed=[50],
        opening_factor_max_temp_diff=6, opening_factor_min_temp_diff=1, min_opening_factor=0.25,
        setpoint_tolerance_start=0.1, setpoint_tolerance_end=0.1, setpoint_tolerance_step=0.1)
    assert forms.output_idf_count(arguments) == 1
    # The defaults of the form are those of AddAccis
    from accim.sim.accis import AddAccis

    parameters = inspect.signature(AddAccis).parameters
    for name in ('vrf_availability_schedule', 'vrf_eer', 'vrf_cop', 'category_cooling_offset',
                 'category_heating_offset', 'setpoint_accuracy', 'debug_ems', 'add_building_averages'):
        assert arguments[name] == parameters[name].default, name


def test_arguments_that_depend_on_the_script_type_and_the_comfort_standards(tmp_path):
    # Full air-conditioning: HVAC mode 0, whatever the boxes of mixed mode
    arguments = forms.add_accis_arguments(_form(tmp_path, script_type='vrf_ac', hvac_mode=[], ventilation_control=[]))
    assert (arguments['hvac_mode'], arguments['ventilation_control']) == ([0], [0])
    assert 'ventilation_setpoint_offset' not in arguments
    assert not any(name.startswith('existing_hvac') for name in arguments)
    # The custom model, with its coefficients; a date for the cooling season
    arguments = forms.add_accis_arguments(_form(tmp_path, comfort_standard=[1, 99], custom_slope='0.4',
                                                cooling_season_start='01/06'))
    assert arguments['custom_slope'] == 0.4 and arguments['custom_heating_offset'] == -3.5
    assert arguments['cooling_season_start'] == '01/06'


def test_arguments_of_the_existing_hvac_systems(tmp_path):
    from accim.sim.accis import AddAccis

    # The defaults of the form are those of AddAccis (an empty availability schedule is None)
    parameters = inspect.signature(AddAccis).parameters
    defaults = {name: parameters[name].default for name in forms.EXISTING_HVAC_DEFAULTS}
    for script_type in ('ex_ac', 'ex_mm'):
        arguments = forms.add_accis_arguments(_form(tmp_path, script_type=script_type))
        assert {name: arguments[name] for name in defaults} == defaults
    arguments = forms.add_accis_arguments(_form(
        tmp_path, script_type='ex_mm', existing_hvac_operative_temperature_control=False,
        existing_hvac_radiant_setpoints=False, existing_hvac_widen_outdoor_temperature_limits=True,
        existing_hvac_ideal_loads_backup=True, existing_hvac_availability_schedule=' Office Hours '))
    assert {name: arguments[name] for name in defaults} == dict(
        existing_hvac_operative_temperature_control=False, existing_hvac_radiant_setpoints=False,
        existing_hvac_widen_outdoor_temperature_limits=True, existing_hvac_ideal_loads_backup=True,
        existing_hvac_availability_schedule='Office Hours')
    for schedule in ('On; 24/7', 'a,b', 'On!'):
        with pytest.raises(FormError, match='existing_hvac_availability_schedule: enter the name of a schedule'):
            forms.add_accis_arguments(_form(tmp_path, script_type='ex_ac',
                                            existing_hvac_availability_schedule=schedule))


def test_number_of_output_idfs(tmp_path):
    arguments = forms.add_accis_arguments(_form(tmp_path, category='1 2 3', hvac_mode=[0, 2],
                                                ventilation_control=[0, 1]))
    # For each category: HVAC mode 0, and HVAC mode 2 with two ventilation controls
    assert forms.output_idf_count(arguments) == 3 * (1 + 2)
    arguments = forms.add_accis_arguments(_form(tmp_path, script_type='ex_ac', category='1 2 3'))
    assert forms.output_idf_count(arguments) == 3
    # The combinations without setpoints are not counted (INT EN16798 has no category 80)
    arguments = forms.add_accis_arguments(_form(tmp_path, category='80'))
    assert forms.output_idf_count(arguments) == 0


def test_arguments_without_output_idfs_say_the_valid_ones(tmp_path):
    arguments = forms.add_accis_arguments(_form(tmp_path, comfort_standard=[2], category='1 2'))
    with pytest.raises(FormError, match=r'2 = INT ASHRAE55 has the categories \[80, 90\]'):
        forms.check_output_idfs(arguments)
    # Comfort mode 2 of comfort standard 24 gives output IDFs only with its offset
    form = _form(tmp_path, comfort_standard=[24], category='80', comfort_mode='2')
    with pytest.raises(FormError, match='needs its offset from the neutral SET'):
        forms.check_output_idfs(forms.add_accis_arguments(form))
    assert forms.check_output_idfs(forms.add_accis_arguments(dict(form, set_offset='2'))) > 0


def test_the_automatic_opening_of_the_windows_in_the_form(tmp_path):
    # Ventilation control 4 (2026-12-28), with the two modes of mixed mode, for the output IDFs and for a zone with its
    # own arguments
    assert list(forms.VENTILATION_CONTROLS) == [0, 1, 2, 3, 4]
    assert forms.zone_field_choices('ventilation_control')[-1] == (
        '4 = Above the comfort temperature; automatic opening')
    for control in ('default', 'rule'):
        form = _form(tmp_path, ventilation_control=[0, 4], mixed_mode_control=control)
        assert forms.check_output_idfs(forms.add_accis_arguments(form)) == 2
    # Not in natural ventilation, which has 0 and 1 only
    form = _form(tmp_path, ventilation_control=[0, 4], hvac_mode=[1, 2])
    assert forms.check_output_idfs(forms.add_accis_arguments(form)) == 3
    # The form begins without any of them, and each HVAC mode has its default: 4 in mixed mode (2026-12-31). So natural
    # ventilation can be checked too, for the output IDFs and for a zone
    assert forms.ADD_ACCIS_DEFAULTS['ventilation_control'] == []
    for modes in ([1], [1, 2], [0, 1, 2]):
        arguments = forms.add_accis_arguments(_form(tmp_path, hvac_mode=modes))
        assert 'ventilation_control' not in arguments and forms.check_output_idfs(arguments) == len(modes)
    zone = forms.add_accis_arguments(_form(tmp_path, zone_arguments=[('Block1:Zone2', 'hvac_mode=1')]))
    assert zone['zone_arguments'] == {'Block1:Zone2': {'hvac_mode': 1}} and forms.zone_arguments_problems(zone) == []
    assert forms.zone_arguments_problems(dict(arguments, zone_arguments={'Block1:Zone2': {'hvac_mode': 1}})) == []
    # With natural ventilation only, those of mixed mode give nothing. With other HVAC modes, AddAccis leaves out its
    # output IDFs, with a warning in the log (until 2027-01-01, the form stopped too)
    for given in ([4], [2, 3]):
        with pytest.raises(FormError, match=r'natural ventilation only \(HVAC mode 1\) has the ventilation controls 0'):
            forms.add_accis_arguments(_form(tmp_path, ventilation_control=given, hvac_mode=[1]))
        for modes in ([1, 2], [0, 1, 2]):
            arguments = forms.add_accis_arguments(_form(tmp_path, ventilation_control=given, hvac_mode=modes))
            assert forms.check_output_idfs(arguments) == len(given) + (0 in modes)
    zone = [('Block1:Zone2', 'ventilation_control=4')]
    assert forms.add_accis_arguments(_form(tmp_path, zone_arguments=zone))['zone_arguments'] == {
        'Block1:Zone2': {'ventilation_control': 4}}


def test_the_modes_of_mixed_mode_in_the_form(tmp_path):
    from accim.sim.ems import mixed_mode_control as mc

    # The two modes of the code (that of a trial with a lock of a development version is gone since 2026-12-28)
    assert list(forms.MIXED_MODE_CONTROLS) == list(mc.CONTROLS) == ['default', 'rule']
    assert forms.ADD_ACCIS_DEFAULTS['mixed_mode_control'] == forms.APMV_DEFAULTS['mixed_mode_control'] == 'default'
    assert not [name for name in (*forms.ADD_ACCIS_DEFAULTS, *forms.APMV_DEFAULTS) if name.startswith('changeover')]
    assert 'mixed_mode_control' not in forms.add_accis_arguments(_form(tmp_path))
    assert forms.add_accis_arguments(_form(tmp_path, mixed_mode_control='rule'))['mixed_mode_control'] == 'rule'
    with pytest.raises(FormError, match="mixed_mode_control: 'trial_and_lock' is not one of default, rule"):
        forms.add_accis_arguments(_form(tmp_path, mixed_mode_control='trial_and_lock'))


@pytest.mark.parametrize('script_type', ['ex_ac', 'ex_mm'])
def test_the_pmv_setpoints_need_the_vrf_systems(tmp_path, script_type):
    with pytest.raises(FormError, match='need the VRF systems of accim .* use the tab "2. PMV-based setpoints"'):
        forms.add_accis_arguments(_form(tmp_path, setpoint_type='pmv', script_type=script_type))
    assert forms.check_output_idfs(forms.add_accis_arguments(_form(tmp_path, setpoint_type='pmv'))) == 1


@pytest.mark.parametrize('text', ['nan', 'inf', '-inf', '1e999'])
def test_the_numbers_of_the_forms_are_finite(text):
    with pytest.raises(FormError, match='is not a number'):
        forms.parse_number(text, 'vrf_eer')


@pytest.mark.parametrize('values, message', [
    (dict(idfs=[]), 'select at least one input IDF'),
    (dict(comfort_standard=[]), 'select at least one comfort standard'),
    (dict(category='one'), "category: 'one' is not a number"),
    (dict(output_frequencies=[]), 'check at least one output frequency'),
    (dict(hvac_mode=[]), 'check at least one HVAC mode'),
    (dict(setpoint_tolerance_step='0'), 'setpoint_tolerance_step: enter a number greater than 0'),
    (dict(cooling_season_end='31/13'), 'cooling_season_end must be a date'),
    (dict(script_type='vrf'), 'script_type: choose one of'),
    (dict(comfort_standard=[99], custom_intercept=''), 'custom_intercept: enter a number'),
    (dict(vrf_eer='0'), 'vrf_eer: enter a number greater than 0'),
    (dict(vrf_cop='-1'), 'vrf_cop: enter a number greater than 0'),
    (dict(vrf_availability_schedule=' '), 'vrf_availability_schedule: enter the name of a schedule'),
    (dict(vrf_availability_schedule='On; 24/7'), 'vrf_availability_schedule: enter the name of a schedule'),
    (dict(setpoint_accuracy='0'), 'setpoint_accuracy: enter a number greater than 0'),
    (dict(category_cooling_offset='x'), "category_cooling_offset: 'x' is not a number"),
])
def test_wrong_values_of_the_form(tmp_path, values, message):
    with pytest.raises(FormError, match=message):
        forms.add_accis_arguments(_form(tmp_path, **values))


def test_the_folder_must_exist(tmp_path):
    with pytest.raises(FormError, match='choose the folder of the input IDFs'):
        forms.add_accis_arguments(_form(tmp_path / 'missing'))


def test_files_of_the_folder(tmp_path):
    for name in ('model.idf', 'model[CS_INT EN16798[CA_3.idf', 'model_pymod.idf', 'Seville.epw', 'notes.txt'):
        (tmp_path / name).write_text('')

    assert forms.input_idfs(tmp_path) == ['model.idf']
    assert forms.simulations(tmp_path, only_accim_idfs=True) == [('model[CS_INT EN16798[CA_3.idf', 'Seville.epw')]
    assert len(forms.simulations(tmp_path, only_accim_idfs=False)) == 3
    assert forms.input_idfs(tmp_path / 'missing') == [] and forms.simulations(tmp_path / 'missing', True) == []


def test_arguments_of_run_ep(tmp_path):
    form = dict(forms.RUN_DEFAULTS, folder=str(tmp_path))

    assert forms.run_ep_arguments(form) == dict(only_accim_idfs=True, confirm=True, processes=2,
                                                energyplus_version='auto', backend='ems')
    for processes in ('0', '1.5', 'two'):
        with pytest.raises(FormError, match='processes'):
            forms.run_ep_arguments(dict(form, processes=processes))
    with pytest.raises(FormError, match='backend: choose one of'):
        forms.run_ep_arguments(dict(form, backend='eppy'))


def test_arguments_of_the_size_of_the_results(tmp_path):
    from accim.run import estimate_results_size

    form = dict(forms.RUN_DEFAULTS, folder=str(tmp_path))

    assert forms.results_size_arguments(form) == dict(simulate=False, only_accim_idfs=True, processes=2)
    assert forms.results_size_arguments(dict(form, simulate=True, only_accim_idfs=False)) == dict(
        simulate=True, only_accim_idfs=False, processes=2)
    assert inspect.signature(estimate_results_size).parameters['simulate'].default is False
    with pytest.raises(FormError, match='processes'):
        forms.results_size_arguments(dict(form, processes='0'))


def test_the_task_of_the_size_of_the_results(monkeypatch):
    import accim.run
    from accim.gui import tasks

    table = pd.DataFrame({'idf': ['a.idf', 'b.idf'], 'simulations': [2, 2], 'total_mb': [60.0, 60.0],
                          'total_kept_mb': [50.0, 50.0]})
    received = []
    monkeypatch.setattr(accim.run, 'estimate_results_size', lambda **kwargs: received.append(kwargs) or table)

    result, sentence = tasks.results_size(dict(simulate=False, only_accim_idfs=True, processes=2))

    assert result is table and received == [dict(simulate=False, only_accim_idfs=True, processes=2)]
    assert sentence == ('The results of the 2 IDFs with the 2 EPWs of the folder (estimated from their outputs): '
                        '120.0 MB, 100.0 MB after "Remove the simulation files".')


def test_the_zones_of_the_hours_within_the_setpoints():
    assert forms.hours_zones(' Building ') == 'building' and forms.hours_zones('all') == 'all'
    assert forms.hours_zones('Zone1, zone2;') == ['Zone1', 'zone2']
    with pytest.raises(FormError, match='enter building, all, or the zones'):
        forms.hours_zones(' , ')


def test_hints_of_the_categories_and_comfort_modes():
    assert forms.categories_hint([1, 99]) == '1 = INT EN16798: 1, 2, 3\n99 = CUSTOM: no categories (any value)'
    assert forms.comfort_modes_hint([22]) == '22 = INT ISO7730: 0'
    assert forms.comfort_standard_choices()[:2] == [(0, '0 = ESP CTE'), (1, '1 = INT EN16798')]


def test_arguments_of_each_zone(tmp_path):
    assert forms.parse_zone_arguments('comfort_standard=2, category=80;hvac_mode=0\ncooling_season_start=01/06') == {
        'comfort_standard': 2, 'category': 80, 'hvac_mode': 0, 'cooling_season_start': '01/06'}
    rows = [('Block1:Zone2', 'comfort_standard=2, category=80'), ('Block1:Zone1', 'setpoint_tolerance=0.25')]

    arguments = forms.add_accis_arguments(_form(tmp_path, zone_arguments=rows))

    assert arguments['zone_arguments'] == {'Block1:Zone2': {'comfort_standard': 2, 'category': 80},
                                           'Block1:Zone1': {'setpoint_tolerance': 0.25}}
    assert 'zone_arguments' not in forms.add_accis_arguments(_form(tmp_path))


@pytest.mark.parametrize('rows, message', [
    ([('Zone1', 'comfort_standard 2')], 'write each argument as name=value'),
    ([('Zone1', 'comf_stand=2')], "'comf_stand' is not an argument of a zone"),
    ([('Zone1', 'category=80, category=90')], 'category is given twice'),
    ([('Zone1', 'category=eighty')], "'eighty' is not a number"),
    ([('Zone1', 'hvac_off_with_windows_open=2')], "hvac_off_with_windows_open: write True or False, not '2'"),
    ([('Zone1', 'hvac_off_with_windows_open=')], "hvac_off_with_windows_open: write True or False, not ''"),
    ([('Zone1', '')], 'give at least one argument'),
    ([('', 'category=80')], 'a row has no zone'),
    ([('Zone1', 'category=80'), ('ZONE1', 'category=90')], "the zone 'ZONE1' is given twice"),
])
def test_wrong_arguments_of_a_zone(tmp_path, rows, message):
    with pytest.raises(FormError, match=message):
        forms.add_accis_arguments(_form(tmp_path, zone_arguments=rows))


def test_the_arguments_of_each_zone_need_temperature_setpoints(tmp_path):
    with pytest.raises(FormError, match='need the adaptive setpoint temperatures'):
        forms.add_accis_arguments(_form(tmp_path, setpoint_type='pmv', zone_arguments=[('Zone1', 'category=80')]))


def test_the_other_arguments_of_add_accis(tmp_path):
    arguments = forms.add_accis_arguments(_form(
        tmp_path, vrf_availability_schedule=' Office Hours ', vrf_eer='3.2', vrf_cop='4', category_cooling_offset='0.5',
        category_heating_offset='-0.5', setpoint_accuracy='2', debug_ems=True))

    assert {name: arguments[name] for name in ('vrf_availability_schedule', 'vrf_eer', 'vrf_cop',
                                               'category_cooling_offset', 'category_heating_offset',
                                               'setpoint_accuracy', 'debug_ems')} == dict(
        vrf_availability_schedule='Office Hours', vrf_eer=3.2, vrf_cop=4, category_cooling_offset=0.5,
        category_heating_offset=-0.5, setpoint_accuracy=2, debug_ems=True)
    # The VRF systems only with their script types
    arguments = forms.add_accis_arguments(_form(tmp_path, script_type='ex_ac', vrf_eer='0'))
    assert not any(name.startswith('vrf_') for name in arguments)


def test_the_fields_of_the_table_of_the_zones():
    fields = {'comfort_standard': '2 = INT ASHRAE55', 'category': '80', 'comfort_mode': '',
              'hvac_mode': '0 = Full air-conditioning', 'ventilation_control': ''}

    text = forms.zone_row_text(fields, ' cooling_season_start=01/06 ', 'Zone1')

    assert text == 'comfort_standard=2, category=80, hvac_mode=0, cooling_season_start=01/06'
    assert forms.split_zone_arguments(text) == (fields, 'cooling_season_start=01/06')
    assert forms.zone_row_text({}, 'comfort_mode=3') == 'comfort_mode=3'
    with pytest.raises(FormError, match='category is given twice'):
        forms.zone_row_text({'category': '80'}, 'category=90')
    with pytest.raises(FormError, match='give at least one argument'):
        forms.zone_row_text({'category': ''}, '')
    # The choices: the categories and comfort modes of the comfort standard of the zone, or of all of them
    assert forms.zone_field_choices('category', '2 = INT ASHRAE55') == ['', '80', '90']
    assert forms.zone_field_choices('comfort_mode', '22') == ['', '0']
    assert forms.zone_field_choices('category')[:4] == ['', '1', '2', '3']
    assert forms.zone_field_choices('comfort_standard')[:2] == ['', '0 = ESP CTE']
    assert forms.zone_field_choices('hvac_mode') == ['', '0 = Full air-conditioning', '1 = Natural ventilation only',
                                                     '2 = Mixed mode']
    with pytest.raises(KeyError):
        forms.zone_field_choices('setpoint_tolerance')


def test_the_arguments_of_the_zones_are_checked_with_the_output_idfs(tmp_path):
    # ASHRAE 55 has no category 3, the category of the output IDF
    with pytest.raises(FormError, match=r'Zone1: category 3 is not a category of comfort_standard 2 \(valid: \[80, '
                                        r'90\]\) \(in 1 output IDF, such as model\[CS_INT EN16798\[CA_3'):
        forms.add_accis_arguments(_form(tmp_path, zone_arguments=[('Zone1', 'comfort_standard=2')]))
    arguments = forms.add_accis_arguments(_form(tmp_path, category='1 2 3',
                                                zone_arguments=[('Zone1', 'comfort_standard=2, category=80')]))
    assert forms.zone_arguments_problems(arguments) == []
    assert forms.zone_arguments_problems(forms.add_accis_arguments(_form(tmp_path))) == []
    # The arguments of mixed mode only with vrf_mm and ex_mm
    with pytest.raises(FormError, match='hvac_mode 2 is not valid with this script type'):
        forms.add_accis_arguments(_form(tmp_path, script_type='vrf_ac', zone_arguments=[('Zone1', 'hvac_mode=2')]))
    # The same problem in several output IDFs is given once
    arguments = forms.add_accis_arguments(_form(tmp_path, setpoint_tolerance_end='0.3'))
    problems = forms.zone_arguments_problems(dict(arguments, zone_arguments={'Zone1': {'comfort_standard': 2}}))
    assert len(problems) == 1 and '(in 3 output IDFs, such as model[CS_INT EN16798[CA_3[CM_3' in problems[0]


def test_the_ems_code_of_the_setpoints_of_the_form(tmp_path):
    from accim.gui import tasks

    form = _form(tmp_path, comfort_standard=[0, 2, 99], category='3 80', comfort_mode='3',
                 zone_arguments=[('Zone1', 'comfort_standard=1, category=2'), ('Zone2', 'setpoint_tolerance=0.2')])

    calls = forms.setpoint_ems_code_calls(form)

    # The category and comfort mode of the form if a comfort standard has only one of them; otherwise all
    assert [title for title, _ in calls] == [
        '0 = ESP CTE: category (all), comfort mode (all)', '2 = INT ASHRAE55: category 80, comfort mode 3',
        '99 = CUSTOM: category (all), comfort mode 3', 'Zone Zone1, 1 = INT EN16798: category 2, comfort mode 3']
    kwargs = dict(calls)
    assert kwargs['99 = CUSTOM: category (all), comfort mode 3']['custom_slope'] == 0.31
    ashrae = kwargs['2 = INT ASHRAE55: category 80, comfort mode 3']
    assert 'custom_slope' not in ashrae and ashrae['setpoint_tolerance'] == 0.1 and ashrae['setpoint_accuracy'] == 10000
    text = tasks.setpoint_ems_code(calls)
    assert all(title in text for title, _ in calls) and 'ComfStand' in text
    assert '! No EMS code: comfort_standard 21 has no setpoints with comfort_mode 0' in tasks.setpoint_ems_code(
        [('CHL', dict(comfort_standard=21, category=80, comfort_mode=0))])
    with pytest.raises(FormError, match='the EMS code of the setpoints is that of the adaptive setpoint temperatures'):
        forms.setpoint_ems_code_calls(_form(tmp_path, setpoint_type='pmv'))


def test_the_forms_take_the_comfort_standards_defined_by_their_data(tmp_path):
    from accim.sim.standards import load_comfort_standards, unregister_comfort_standard

    title = '101 = JPN Aqilah 2025 (dwellings, free-running)'
    (tmp_path / 'model.idf').write_text('')
    (tmp_path / 'weather.epw').write_text('')
    assert forms.registered_metric_standards([1, 99, 101]) == []
    load_comfort_standards(REPO / 'accim' / 'sample_files' / 'comfort_standards' / 'jpn_aqilah2025_fr.yaml')
    try:
        assert forms.comfort_standard_choices()[-1] == (101, title)
        assert forms.zone_field_choices('comfort_standard')[-1] == title
        assert forms.zone_field_choices('category', title) == ['', '80', '90']
        assert forms.zone_field_choices('comfort_mode', title) == ['', '0', '1', '2', '3']
        assert forms.categories_hint([101]) == f'{title}: 90, 80'
        # Its outdoor metric is calculated by the EMS, which the weather file begins
        assert forms.registered_metric_standards([1, 99, 101]) == [101]
        form = _form(tmp_path, comfort_standard=[101], category='80', comfort_mode='1', epw='weather.epw')
        arguments = forms.add_accis_arguments(form)
        assert arguments['epw'] == str(tmp_path / 'weather.epw') and 'custom_slope' not in arguments
        assert 'epw' not in forms.add_accis_arguments(dict(form, epw=''))
        with pytest.raises(FormError, match='epw: .* is not a file'):
            forms.add_accis_arguments(dict(form, epw='missing.epw'))
        [(call, kwargs)] = forms.setpoint_ems_code_calls(form)
        assert call == f'{title}: category 80, comfort mode 1'
        assert kwargs['epw'] == str(tmp_path / 'weather.epw') and 'custom_outdoor_metric' not in kwargs
        # The weather file is not that of the other comfort standards
        calls = dict(forms.setpoint_ems_code_calls(dict(form, comfort_standard=[1, 101], category='1 80')))
        assert 'epw' not in calls['1 = INT EN16798: category 1, comfort mode 1']
    finally:
        unregister_comfort_standard(101)


def test_jpn_aqilah_2025_in_the_form(tmp_path):
    # Its static setpoints (accim.sim.ems.static_setpoints), with the defaults of AddAccis, only if a zone has it
    from accim.sim.accis import AddAccis

    defaults = inspect.signature(AddAccis).parameters
    assert {name: float(forms.ADD_ACCIS_DEFAULTS[name]) for name in forms.STATIC_SETPOINT_FIELDS} == {
        name: defaults[name].default for name in forms.STATIC_SETPOINT_FIELDS}
    assert not set(forms.STATIC_SETPOINT_FIELDS) & set(forms.add_accis_arguments(_form(tmp_path)))
    form = _form(tmp_path, comfort_standard=[23], category='80', comfort_mode='0', static_heating_setpoint='19',
                 static_cooling_setpoint='26.5')
    arguments = forms.add_accis_arguments(form)
    assert (arguments['static_heating_setpoint'], arguments['static_cooling_setpoint']) == (19, 26.5)
    zones = forms.add_accis_arguments(dict(form, comfort_standard=[1], category='2', comfort_mode='3',
                                           zone_arguments=[('Zone1', 'comfort_standard=23, category=80')]))
    assert zones['static_heating_setpoint'] == 19
    with pytest.raises(FormError, match=r'static_heating_setpoint \(27\) must be lower than static_cooling_setpoint'):
        forms.add_accis_arguments(dict(form, static_heating_setpoint='27'))
    # The weather file begins its running mean of EN 16798-1 (finding B4-1 of the review of 1.2.0)
    assert forms.weather_file_standards([1, 23, 99]) == [23]
    (tmp_path / 'weather.epw').write_text('')
    arguments = forms.add_accis_arguments(dict(form, epw='weather.epw'))
    assert arguments['epw'] == str(tmp_path / 'weather.epw') and 'custom_outdoor_metric' not in arguments
    [(title, kwargs)] = forms.setpoint_ems_code_calls(dict(form, epw='weather.epw'))
    assert kwargs['epw'] == str(tmp_path / 'weather.epw') and kwargs['static_cooling_setpoint'] == 26.5
    assert 'PREDEFINED_MODEL_PARAMETERS' in forms.__all__
    assert {'static_heating_setpoint', 'static_cooling_setpoint'} <= set(forms.PREDEFINED_MODEL_PARAMETERS)


def test_int_sun_2026_set_in_the_form(tmp_path):
    # Comfort standard 24 in AddAccis (since 2026-12-10): the form offers it, with the arguments of its hook and of
    # the feedback of the EMS (empty for their defaults) and the static setpoints of the timesteps without them
    from accim.gui import tasks
    from accim.sim.accis import AddAccis

    title = '24 = INT Sun, Brager & Schiavon 2026 (causal SET band)'
    assert (24, title) in forms.comfort_standard_choices()
    # A zone cannot have it alone, so the table of the zones does not offer it
    assert 24 not in [number for number, _ in forms.comfort_standard_choices(hook_standards=False)]
    assert [number for number, _ in forms.comfort_standard_choices(hook_standards=False)] == \
        [number for number, _ in forms.comfort_standard_choices() if number != 24]
    assert forms.SUN2026_STANDARDS == (24,) and forms.STATIC_SETPOINT_STANDARDS == (23, 24)
    assert list(forms.SUN2026_FIELDS) == ['tsv_limit', 'set_offset', 'ems_relaxation', 'ems_slope']
    defaults = inspect.signature(AddAccis).parameters
    assert all(defaults[name].default is None and forms.ADD_ACCIS_DEFAULTS[name] == ''
               for name in forms.SUN2026_FIELDS)
    assert {'SUN2026_FIELDS', 'SUN2026_STANDARDS', 'sun2026_arguments'} <= set(forms.__all__)
    form = _form(tmp_path, comfort_standard=[24], category='80', comfort_mode='1 2', tsv_limit='0.7',
                 set_offset='2.5', ems_relaxation='0.4', ems_slope='0.9', static_heating_setpoint='19')
    assert forms.sun2026_arguments(form) == dict(tsv_limit=0.7, set_offset=2.5, ems_relaxation=0.4, ems_slope=0.9)
    assert forms.sun2026_arguments(_form(tmp_path)) == {}
    # A number 0 of a form made by a program is a value, which the check of the arguments gets (it was taken as an
    # empty field); and so in the limits of the setpoints and in the temperatures of report_hours_below
    with pytest.raises(forms.FormError, match='set_offset must be greater than 0'):
        forms.sun2026_arguments(dict(form, set_offset=0))
    assert forms.setpoint_limit_arguments(_form(tmp_path, heating_setpoint_minimum=0, report_hours_below=0)) == dict(
        heating_setpoint_minimum=0, report_hours_below=[0])
    arguments = forms.add_accis_arguments(form)
    assert {name: arguments[name] for name in (*forms.SUN2026_FIELDS, *forms.STATIC_SETPOINT_FIELDS)} == dict(
        tsv_limit=0.7, set_offset=2.5, ems_relaxation=0.4, ems_slope=0.9, static_heating_setpoint=19,
        static_cooling_setpoint=28)
    assert forms.output_idf_count(arguments) == 2
    # Without the offset, comfort mode 2 gives no output IDF
    arguments = forms.add_accis_arguments(dict(form, set_offset=''))
    assert 'set_offset' not in arguments and forms.output_idf_count(arguments) == 1
    # Without comfort standard 24, or with the PMV-based setpoints, AddAccis does not get its arguments
    for values in (dict(comfort_standard=[1], category='1'), dict(setpoint_type='pmv')):
        assert not set(forms.SUN2026_FIELDS) & set(forms.add_accis_arguments(dict(form, **values)))
    for values, message in ((dict(tsv_limit='0.6'), r'tsv_limit must be 0\.5 \(the band of Sun, Brager & Schiavon, '
                                                    r'2026\) or one of \[0\.7, 1\.0\] \(extrapolated\), not 0\.6\.'),
                            (dict(set_offset='x'), "set_offset: 'x' is not a number"),
                            (dict(ems_relaxation='2'), 'ems_relaxation must be greater than 0 and not greater than 1'),
                            (dict(ems_slope='-1'), 'ems_slope must be greater than 0, not -1.0')):
        with pytest.raises(FormError, match=message):
            forms.add_accis_arguments(dict(form, **values))
    # All the zones of its output IDFs have it, with its category and comfort mode; no zone of the others has it
    for rows, message in (
            ([('Zone1', 'comfort_standard=1, category=1')],
             r'Zone1: the hook of comfort standard 24 \(.*\) sets the setpoints of all the zones of the model, with '
             r'one category and one comfort mode: the zone cannot have another comfort_standard, category in the '
             r'output IDFs of that comfort standard \(in 2 output IDFs, such as '
             r'model\[CS_INT Sun2026 SET\[CA_80\[CM_1'),
            ([('Zone1', 'category=90')], r'the zone cannot have another category in the output IDFs of that comfort '
                                         r'standard')):
        with pytest.raises(FormError, match=message):
            forms.add_accis_arguments(dict(form, zone_arguments=rows))
    with pytest.raises(FormError, match=r'Zone1: comfort standard 24 \(.*\) cannot be that of some zones only: its '
                                        r'hook sets the setpoints of all the zones of the model \(give it in '
                                        r'comfort_standard\) \(in 2 output IDFs'):
        forms.add_accis_arguments(dict(form, comfort_standard=[1], category='1',
                                       zone_arguments=[('Zone1', 'comfort_standard=24, category=80')]))
    arguments = forms.add_accis_arguments(dict(form, zone_arguments=[('Zone1', 'setpoint_tolerance=0.3')]))
    assert arguments['zone_arguments'] == {'Zone1': {'setpoint_tolerance': 0.3}}
    # Its EMS code: that of the timesteps without the setpoints of its hook, with the static setpoints of the form
    [(shown, kwargs)] = forms.setpoint_ems_code_calls(form)
    assert shown == f'{title}: category 80, comfort mode (all)'
    assert (kwargs['comfort_standard'], kwargs['category'], kwargs['comfort_mode']) == (24, 80, None)
    assert (kwargs['static_heating_setpoint'], kwargs['static_cooling_setpoint']) == (19, 28)
    assert not set(forms.SUN2026_FIELDS) & set(kwargs)
    text = tasks.setpoint_ems_code([(shown, kwargs)])
    assert 'run SetAST_CS24_0' in text and 'set StaticAHST = 19' in text and '! No EMS code' not in text


def test_the_outdoor_metric_of_the_custom_model_in_the_form(tmp_path):
    from accim.sim.ems.outdoor_metric import OUTDOOR_METRICS

    # The metrics of the list are those of accim, in the order of their codes
    assert list(forms.CUSTOM_OUTDOOR_METRICS) == list(OUTDOOR_METRICS)
    # Only with the custom model; 'pmot' and the defaults of AddAccis by default, without a weather file
    assert 'custom_outdoor_metric' not in forms.add_accis_arguments(_form(tmp_path))
    arguments = forms.add_accis_arguments(_form(tmp_path, comfort_standard=[99]))
    assert {name: arguments[name] for name in ('custom_outdoor_metric', 'custom_alpha', 'custom_days')} == dict(
        custom_outdoor_metric='pmot', custom_alpha=0.8, custom_days=30)
    assert 'epw' not in arguments
    from accim.sim.accis import AddAccis

    parameters = inspect.signature(AddAccis).parameters
    assert all(arguments[name] == parameters[name].default
               for name in ('custom_outdoor_metric', 'custom_alpha', 'custom_days'))
    # The weather file, relative to the folder
    (tmp_path / 'weather.epw').write_text('')
    arguments = forms.add_accis_arguments(_form(tmp_path, comfort_standard=[99], custom_outdoor_metric='monthly_mean',
                                                epw='weather.epw', custom_alpha='0.7', custom_days='7'))
    assert (arguments['custom_outdoor_metric'], arguments['custom_alpha'], arguments['custom_days']) == (
        'monthly_mean', 0.7, 7)
    assert arguments['epw'] == os.path.join(str(tmp_path), 'weather.epw')
    for values, message in ((dict(custom_outdoor_metric='monthly_mean'), "epw: the outdoor metric 'monthly_mean'"),
                            (dict(epw='missing.epw'), 'is not a file'),
                            (dict(custom_outdoor_metric='weekly'), 'custom_outdoor_metric: choose one of'),
                            (dict(custom_alpha='1.5'), 'custom_alpha: enter a number between 0 and 1'),
                            (dict(custom_days='7.5'), 'custom_days: enter an integer')):
        with pytest.raises(FormError, match=message):
            forms.add_accis_arguments(_form(tmp_path, comfort_standard=[99], **values))
    # In the table of the zones, by name or by code
    assert forms.parse_zone_arguments('custom_outdoor_metric=rmot_alpha, custom_alpha=0.7') == dict(
        custom_outdoor_metric='rmot_alpha', custom_alpha=0.7)
    assert forms.parse_zone_arguments('custom_outdoor_metric=5') == dict(custom_outdoor_metric='ndrm')
    with pytest.raises(FormError, match="'weekly' is not an outdoor metric of the custom model"):
        forms.parse_zone_arguments('custom_outdoor_metric=weekly')
    # The EMS code of the form, with the outdoor metric of the custom model only
    calls = dict(forms.setpoint_ems_code_calls(_form(tmp_path, comfort_standard=[1, 99], category='2',
                                                     custom_outdoor_metric='rmot_alpha')))
    custom = next(kwargs for title, kwargs in calls.items() if title.startswith('99'))
    en16798 = next(kwargs for title, kwargs in calls.items() if title.startswith('1 '))
    assert custom['custom_outdoor_metric'] == 'rmot_alpha' and 'custom_outdoor_metric' not in en16798
    from accim.gui import tasks

    assert '! --- SetOutdoorMetric_<zone>: the outdoor metric of the zone, Tout_metric ---' in tasks.setpoint_ems_code(
        [('99', custom)])


def test_the_minimum_and_maximum_of_the_setpoints_in_the_form(tmp_path):
    from accim.constants import EN16798_TABLE_B2
    from accim.gui import tasks

    # None by default (empty fields), as in AddAccis
    arguments = forms.add_accis_arguments(_form(tmp_path))
    assert not {'heating_setpoint_minimum', 'cooling_setpoint_maximum', 'report_hours_below'} & set(arguments)
    # The choices of Table B.2 of EN 16798-1 are its values
    assert list(forms.EN16798_TABLE_B2_CHOICES.values()) == list(EN16798_TABLE_B2.values())
    assert forms.EN16798_TABLE_B2_CHOICES['Residential, category II: 20.0 / 26.0 °C'] == (20.0, 26.0)
    arguments = forms.add_accis_arguments(_form(tmp_path, heating_setpoint_minimum='20',
                                                cooling_setpoint_maximum=' 26 ', report_hours_below='18, 17.5 16'))
    assert (arguments['heating_setpoint_minimum'], arguments['cooling_setpoint_maximum']) == (20, 26)
    assert arguments['report_hours_below'] == [18, 17.5, 16]
    arguments = forms.add_accis_arguments(_form(tmp_path, cooling_setpoint_maximum='25.5'))
    assert arguments['cooling_setpoint_maximum'] == 25.5 and 'heating_setpoint_minimum' not in arguments
    # The occupied hours below some temperatures also with the PMV-based setpoints, which have no minimum nor maximum
    arguments = forms.add_accis_arguments(_form(tmp_path, setpoint_type='pmv', report_hours_below='18'))
    assert arguments['report_hours_below'] == [18]
    for values, message in ((dict(heating_setpoint_minimum='27', cooling_setpoint_maximum='26'), 'must be lower than'),
                            (dict(heating_setpoint_minimum='x'), "heating_setpoint_minimum: 'x' is not a number"),
                            (dict(setpoint_type='pmv', cooling_setpoint_maximum='26'), 'PMV-based setpoints have '
                                                                                       'neither minimum nor maximum'),
                            (dict(report_hours_below='18 18'), 'repeated temperatures')):
        with pytest.raises(FormError, match=message):
            forms.add_accis_arguments(_form(tmp_path, **values))
    # In the table of the zones, and in the EMS code of the form and of the zones
    assert forms.parse_zone_arguments('heating_setpoint_minimum=21, cooling_setpoint_maximum=25.5') == dict(
        heating_setpoint_minimum=21, cooling_setpoint_maximum=25.5)
    # The names of the development of accim 1.2.0 (task H1), in the session files saved with them
    assert forms.parse_zone_arguments('heating_setpoint_floor=21, cooling_setpoint_ceiling=25.5') == dict(
        heating_setpoint_minimum=21, cooling_setpoint_maximum=25.5)
    assert forms.current_names({'heating_setpoint_floor': '20', 'category': '2'}) == {'category': '2',
                                                                                      'heating_setpoint_minimum': '20'}
    assert forms.current_names({'heating_setpoint_floor': '20', 'heating_setpoint_minimum': '21'}) == {
        'heating_setpoint_minimum': '21'}
    calls = dict(forms.setpoint_ems_code_calls(_form(
        tmp_path, category='2', heating_setpoint_minimum='20', report_hours_below='18',
        zone_arguments=[('Zone1', 'comfort_standard=2, category=80, cooling_setpoint_maximum=25')])))
    en16798, zone = (next(kwargs for title, kwargs in calls.items() if title.startswith(start))
                     for start in ('1 ', 'Zone Zone1'))
    assert en16798['heating_setpoint_minimum'] == 20 and 'cooling_setpoint_maximum' not in en16798
    assert (zone['heating_setpoint_minimum'], zone['cooling_setpoint_maximum']) == (20, 25)
    assert 'report_hours_below' not in en16798
    text = tasks.setpoint_ems_code([('1', en16798)])
    assert '! --- ApplySetpointLimits_<zone>' in text and 'set AHST = AHSTmin' in text
    assert 'set ACST = ACSTmax' not in text


def test_the_long_term_discomfort_in_the_form(tmp_path):
    # Not reported by default, as in AddAccis
    assert 'report_long_term_discomfort' not in forms.add_accis_arguments(_form(tmp_path))
    assert forms.ADD_ACCIS_DEFAULTS['report_long_term_discomfort'] is False
    arguments = forms.add_accis_arguments(_form(tmp_path, report_long_term_discomfort=True))
    assert arguments['report_long_term_discomfort'] is True
    # It needs the adaptive setpoint temperatures
    with pytest.raises(FormError, match='report_long_term_discomfort: the long-term discomfort needs the adaptive '
                                        'setpoint temperatures'):
        forms.add_accis_arguments(_form(tmp_path, setpoint_type='pmv', report_long_term_discomfort=True))
    # Its range: the setpoints without the tolerance by default, or a constant range of EN 16798-1, Table B.2
    assert forms.ADD_ACCIS_DEFAULTS['long_term_range'] == ''
    assert 'long_term_range' not in arguments
    assert list(forms.LONG_TERM_RANGE_CHOICES) == list(forms.EN16798_TABLE_B2_CHOICES)
    arguments = forms.add_accis_arguments(_form(tmp_path, report_long_term_discomfort=True,
                                                long_term_range='Office, category III: 19.0 / 27.0 °C'))
    assert arguments['long_term_range'] == ('en16798', 3, 'office')
    from accim.sim.ems.long_term_discomfort import long_term_limits
    assert all(long_term_limits(value) == forms.EN16798_TABLE_B2_CHOICES[label]
               for label, value in forms.LONG_TERM_RANGE_CHOICES.items())
    with pytest.raises(FormError, match=r'long_term_range: the range of the long-term discomfort needs its box'):
        forms.add_accis_arguments(_form(tmp_path, long_term_range='Office, category III: 19.0 / 27.0 °C'))
    with pytest.raises(FormError, match='long_term_range: choose a range of EN 16798-1, Table B.2, or none'):
        forms.add_accis_arguments(_form(tmp_path, report_long_term_discomfort=True, long_term_range='Category II'))


def test_the_regimes_of_the_custom_model_in_the_form(tmp_path):
    from accim.gui import tasks
    from accim.sim.arguments import CustomRegime

    text = 'metric_below 10: 0.31 17.8 3.5 -3.5 10 33.5 10 33.5;\n Always: 0.33, 18.8, 2, -3, 10, 30, 10, 30'
    regimes = [CustomRegime(0.31, 17.8, 3.5, -3.5, 10, 33.5, 10, 33.5, ('metric_below', 10)),
               CustomRegime(0.33, 18.8, 2, -3, 10, 30, 10, 30)]
    assert forms.parse_custom_regimes(text) == regimes
    assert forms.parse_custom_regimes(' ') == [] and forms.parse_custom_regimes(None) == []
    assert forms.parse_custom_regimes('metric_between -2 7.5: 0.3 17 2 -2 10 30 10 30\nhvac_off: 1 2 3 -3 4 5 6 7') == [
        CustomRegime(0.3, 17, 2, -2, 10, 30, 10, 30, ('metric_between', (-2, 7.5))),
        CustomRegime(1, 2, 3, -3, 4, 5, 6, 7, 'hvac_off')]
    for wrong, message in (('0.31 17.8 3.5 -3.5 10 33.5 10 33.5', 'as its condition, a colon and its 8 coefficients'),
                           ('winter: 0.31 17.8 3.5 -3.5 10 33.5 10 33.5', "'winter' \\(regime 1\\) is not a condition"),
                           ('metric_below: 0.31 17.8 3.5 -3.5 10 33.5 10 33.5', 'is not a condition'),
                           ('always 3: 0.31 17.8 3.5 -3.5 10 33.5 10 33.5', 'is not a condition'),
                           ('always: 0.31 17.8', 'the regime 1 needs 8 coefficients'),
                           ('metric_between 20 10: 1 2 3 -3 4 5 6 7', 'regime 1: The condition .metric_between.'),
                           ('always: 1 2 3 -3 4 5 6 7; cooling_season: 1 2 3 -3 4 5 6 7', 'only the last regime'),
                           ('metric_above x: 1 2 3 -3 4 5 6 7', "custom_regimes: 'x' is not a number"),
                           ('always: 1 2 3 -3 4 5 6 7 metric=ndrm', "'metric=ndrm' \\(regime 1\\) is not an option"),
                           ('always: 1 2 3 -3 4 5 6 7 days=7', 'alpha and days of a regime of the custom model'),
                           ('always: 1 2 3 -3 4 5 6 7 outdoor_metric=weekly', 'custom_outdoor_metric must be one of')):
        with pytest.raises(FormError, match=message):
            forms.parse_custom_regimes(wrong)
    # The outdoor metric of a regime (task H5 of the review of accim 1.2.0)
    assert forms.parse_custom_regimes('metric_below 10: 0.31 17.8 3.5 -3.5 10 33.5 10 33.5 outdoor_metric=rmot_alpha '
                                      'alpha=0.7; always: 0.33, 18.8, 2, -3, 10, 30, 10, 30, outdoor_metric=5 '
                                      'days=7') == [
        CustomRegime(0.31, 17.8, 3.5, -3.5, 10, 33.5, 10, 33.5, ('metric_below', 10), 'rmot_alpha', alpha=0.7),
        CustomRegime(0.33, 18.8, 2, -3, 10, 30, 10, 30, outdoor_metric='ndrm', days=7)]
    assert 'outdoor_metric=name' in forms.CUSTOM_REGIMES_HINT
    # Only with the custom model, and none by default (an empty field), as in AddAccis
    assert 'custom_regimes' not in forms.add_accis_arguments(_form(tmp_path, comfort_standard=[99]))
    assert 'custom_regimes' not in forms.add_accis_arguments(_form(tmp_path, custom_regimes=text))
    arguments = forms.add_accis_arguments(_form(tmp_path, comfort_standard=[1, 99], custom_regimes=text))
    assert arguments['custom_regimes'] == regimes
    for values, message in ((dict(script_type='vrf_ac', custom_regimes='hvac_on: 1 2 3 -3 4 5 6 7'),
                             'the conditions hvac_off and hvac_on need mixed mode'),
                            (dict(setpoint_type='pmv', custom_regimes=text), 'do not use the custom model')):
        with pytest.raises(FormError, match=message):
            forms.add_accis_arguments(_form(tmp_path, comfort_standard=[99], **values))
    # The EMS code of the form: the regimes of the custom model only, with the script type
    calls = dict(forms.setpoint_ems_code_calls(_form(tmp_path, comfort_standard=[1, 99], category='2',
                                                     custom_regimes=f'hvac_off: 1 2 3 -3 4 5 6 7; {text}')))
    custom = next(kwargs for title, kwargs in calls.items() if title.startswith('99'))
    en16798 = next(kwargs for title, kwargs in calls.items() if title.startswith('1 '))
    assert custom['custom_regimes'][1:] == regimes and custom['script_type'] == 'vrf_mm'
    assert 'custom_regimes' not in en16798 and 'script_type' not in en16798
    text = tasks.setpoint_ems_code([('99', custom)])
    assert ('! --- SelectCustomRegime_<zone>: the regime of the custom model of the timestep (1 = hvac_off, '
            '2 = metric_below 10, 3 = always), which sets its inputs ---') in text
    assert 'if <zone>_CoolCoil==0' in text.split('\n')


def _apmv_form(folder, **values):
    return dict(dict(forms.APMV_DEFAULTS, folder=str(folder), idf='model.idf'), **values)


def test_arguments_of_the_apmv_setpoints(tmp_path):
    (tmp_path / 'model.idf').write_text('')

    arguments = forms.apmv_arguments(_apmv_form(tmp_path))

    assert arguments == dict(
        idf='model.idf', output_idf='model_aPMV.idf', index='apmv', energyplus_version='auto', add_vrf_system=True,
        supply_air_temp_input_method='temperature difference', always_occupied=False,
        apmv=dict(output_frequencies=['hourly'], other_pmv_related_outputs=True, adaptive_coefficient_cooling=0.293,
                  adaptive_coefficient_heating=-0.293, pmv_cooling_setpoint=0.5, pmv_heating_setpoint=-0.5,
                  cooling_setpoint_tolerance_cooling_season=-0.1, cooling_setpoint_tolerance_heating_season=-0.1,
                  heating_setpoint_tolerance_cooling_season=0.1, heating_setpoint_tolerance_heating_season=0.1,
                  cooling_season_start=121, cooling_season_end=274, verbose=True, adaptive_coefficient_by='season'),
        pmv_inputs={})
    # The defaults of the form are those of apply_apmv_setpoints
    from accim.sim.apmv import apply_apmv_setpoints

    defaults = inspect.signature(apply_apmv_setpoints).parameters
    for name, value in arguments['apmv'].items():
        if name not in ('output_frequencies', 'verbose'):
            assert defaults[name].default == value, name
    arguments = forms.apmv_arguments(_apmv_form(tmp_path, output_idf='new.idf', air_velocity='0.2',
                                                activity_level=' '))
    assert arguments['output_idf'] == 'new.idf' and arguments['pmv_inputs'] == {'air_velocity': 0.2}


@pytest.mark.parametrize('values, message', [
    (dict(idf=''), 'idf: choose the input IDF'),
    (dict(idf='other.idf'), "'other.idf' is not in the folder"),
    (dict(output_idf='model.idf'), 'must differ from that of the input IDF'),
    (dict(output_idf='results/new.idf'), 'enter the name of an IDF file'),
    (dict(output_idf='new.txt'), 'enter the name of an IDF file'),
    (dict(output_frequencies=[]), 'check at least one output frequency'),
    (dict(pmv_cooling_setpoint='high'), "'high' is not a number"),
    (dict(cooling_season_end='31/13'), 'cooling_season_end must be a date'),
])
def test_wrong_arguments_of_the_apmv_setpoints(tmp_path, values, message):
    (tmp_path / 'model.idf').write_text('')
    with pytest.raises(FormError, match=message):
        forms.apmv_arguments(_apmv_form(tmp_path, **values))


def test_the_apmv_setpoints_of_each_zone(tmp_path):
    (tmp_path / 'model.idf').write_text('')
    rows = [('Block1:Zone1', 'pmv_cooling_setpoint=0.7, cooling_setpoint_tolerance_cooling_season=-0.2'),
            ('Block1:Zone2', 'adaptive_coefficient_cooling=0.3')]

    apmv = forms.apmv_arguments(_apmv_form(tmp_path, zone_setpoints=rows))['apmv']

    # The setpoints that some zones change are dictionaries, with the value of the form for the other zones
    assert apmv['pmv_cooling_setpoint'] == {'Block1:Zone1': 0.7} and apmv['default_pmv_cooling_setpoint'] == 0.5
    assert apmv['cooling_setpoint_tolerance_cooling_season'] == {'Block1:Zone1': -0.2}
    assert apmv['default_cooling_setpoint_tolerance_cooling_season'] == -0.1
    assert apmv['adaptive_coefficient_cooling'] == {'Block1:Zone2': 0.3}
    assert apmv['default_adaptive_coefficient_cooling'] == 0.293
    assert apmv['pmv_heating_setpoint'] == -0.5 and 'default_pmv_heating_setpoint' not in apmv
    fields = {'adaptive_coefficient_cooling': '', 'adaptive_coefficient_heating': '', 'pmv_cooling_setpoint': '0.7',
              'pmv_heating_setpoint': '', 'expectancy_factor': ''}
    text = forms.apmv_zone_row_text(fields, 'cooling_setpoint_tolerance_cooling_season=-0.2')
    assert text == rows[0][1]
    assert forms.split_apmv_zone_setpoints(text) == (fields, 'cooling_setpoint_tolerance_cooling_season=-0.2')
    with pytest.raises(FormError, match="'activity_level' is not a PMV-based setpoint of a zone"):
        forms.apmv_arguments(_apmv_form(tmp_path, zone_setpoints=[('Z', 'activity_level=100')]))
    with pytest.raises(FormError, match="the zone 'z' is given twice"):
        forms.apmv_arguments(_apmv_form(tmp_path, zone_setpoints=[('Z', 'pmv_cooling_setpoint=1'),
                                                                  ('z', 'pmv_cooling_setpoint=1')]))


def test_the_epmv_and_pmv_setpoints_of_the_form(tmp_path):
    from accim.sim.apmv import apply_epmv_setpoints

    (tmp_path / 'model.idf').write_text('')

    arguments = forms.apmv_arguments(_apmv_form(tmp_path, index='epmv'))
    # Only the setpoints of the ePMV, with its options; the defaults of the form are those of apply_epmv_setpoints
    assert arguments['index'] == 'epmv' and arguments['output_idf'] == 'model_ePMV.idf'
    apmv = arguments['apmv']
    assert 'adaptive_coefficient_cooling' not in apmv and 'adaptive_coefficient_heating' not in apmv
    defaults = inspect.signature(apply_epmv_setpoints).parameters
    for name in ('expectancy_factor', 'pmv_cooling_setpoint', 'apply_to_heating', 'metabolic_correction',
                 'heating_setpoint_tolerance_heating_season', 'cooling_season_start'):
        assert apmv[name] == defaults[name].default, name
    apmv = forms.apmv_arguments(_apmv_form(tmp_path, index='epmv', metabolic_correction=True,
                                           zone_setpoints=[('Block1:Zone1', 'expectancy_factor=0.6')]))['apmv']
    assert apmv['metabolic_correction'] is True and apmv['apply_to_heating'] is False
    assert apmv['expectancy_factor'] == {'Block1:Zone1': 0.6} and apmv['default_expectancy_factor'] == 0.8

    arguments = forms.apmv_arguments(_apmv_form(tmp_path, index='pmv'))
    assert arguments['output_idf'] == 'model_PMV.idf'
    assert not {'adaptive_coefficient_cooling', 'expectancy_factor', 'metabolic_correction'} & set(arguments['apmv'])
    # The forms of the sessions of accim 1.1.0 have no index: the aPMV
    form = _apmv_form(tmp_path)
    del form['index']
    assert forms.apmv_arguments(form)['index'] == 'apmv'


@pytest.mark.parametrize('values, message', [
    (dict(index='athb'), "index: choose one of"),
    (dict(index='epmv', expectancy_factor='0.4'), 'expectancy_factor: 0.4 is not between 0.5 and 1.0'),
    (dict(index='epmv', zone_setpoints=[('Z', 'expectancy_factor=1.2')]), '1.2 is not between 0.5 and 1.0'),
    (dict(index='epmv', zone_setpoints=[('Z', 'adaptive_coefficient_cooling=0.3')]),
     r"zone_setpoints of 'Z': \['adaptive_coefficient_cooling'\] are not setpoints of the ePMV"),
    (dict(index='apmv', zone_setpoints=[('Z', 'expectancy_factor=0.7')]), 'are not setpoints of the aPMV'),
    (dict(index='pmv', zone_setpoints=[('Z', 'expectancy_factor=0.7')]), 'are not setpoints of the PMV'),
])
def test_wrong_arguments_of_the_epmv_and_pmv_setpoints(tmp_path, values, message):
    (tmp_path / 'model.idf').write_text('')
    with pytest.raises(FormError, match=message):
        forms.apmv_arguments(_apmv_form(tmp_path, **values))


def test_the_indices_of_the_form_are_those_of_accim():
    from accim.sim import apmv
    from accim.sim.pmv_index import PMV_INDICES

    assert set(forms.PMV_INDEX_FUNCTIONS) == set(PMV_INDICES) == set(forms.PMV_INDEX_NAMES)
    for index, pmv_index in PMV_INDICES.items():
        assert forms.PMV_INDEX_NAMES[index] == pmv_index.name
        assert forms.PMV_INDEX_PARAMETERS[index] == tuple(p.argument for p in pmv_index.parameters)
        function = getattr(apmv, forms.PMV_INDEX_FUNCTIONS[index])
        assert set(forms.index_setpoint_fields(index)) <= set(inspect.signature(function).parameters)
    assert set(forms.EPMV_OPTIONS) == set(PMV_INDICES['epmv'].options)
    assert set(forms.APMV_OPTIONS) == set(PMV_INDICES['apmv'].options)
    from accim.sim.pmv_index import ADAPTIVE_COEFFICIENT_BY
    assert forms.ADAPTIVE_COEFFICIENT_BY == ADAPTIVE_COEFFICIENT_BY


def test_the_adaptive_coefficients_of_the_form(tmp_path):
    from accim.constants import APMV_ADAPTIVE_COEFFICIENTS

    (tmp_path / 'model.idf').write_text('')
    apmv = forms.apmv_arguments(_apmv_form(tmp_path, adaptive_coefficient_by='pmv_sign'))['apmv']
    assert apmv['adaptive_coefficient_by'] == 'pmv_sign'
    assert 'adaptive_coefficient_by' not in forms.apmv_arguments(_apmv_form(tmp_path, index='epmv'))['apmv']
    with pytest.raises(FormError, match='adaptive_coefficient_by: choose one of'):
        forms.apmv_arguments(_apmv_form(tmp_path, adaptive_coefficient_by='sign'))
    # The catalogue fills the fields of the coefficients
    assert forms.adaptive_coefficient_choices() == [''] + list(APMV_ADAPTIVE_COEFFICIENTS)
    assert forms.adaptive_coefficient_entry('') == ('', '', '')
    cooling, heating, description = forms.adaptive_coefficient_entry('gbt50785_cold_general')
    assert (cooling, heating) == ('0.24', '-0.5') and 'GB/T 50785-2012' in description
    assert description.endswith('grade standard.')
    cooling, heating, description = forms.adaptive_coefficient_entry('zhang2024_Aw')
    assert (cooling, heating) == ('0.36', '') and 'grade literature: check the coefficients' in description
    assert 'no coefficient for heating' in description
    with pytest.raises(FormError, match="'Aw' is not in the catalogue"):
        forms.adaptive_coefficient_entry('Aw')


#: The arguments of the mixed mode of the PMV-based setpoints that the form gives with the defaults of its fields: with
#: the automatic opening, not those of the opening factor, which are those of ventilation control 2
_PMV_WINDOWS = dict(mixed_mode=True, ventilation_control=4, ventilation_setpoint_offset=0, min_outdoor_temp=-50,
                    max_wind_speed=50)
_PMV_OPENING_FACTOR = dict(opening_factor_max_temp_diff=6, opening_factor_min_temp_diff=1, min_opening_factor=0.25)
_PMV_WINDOWS_BY_TEMPERATURES = dict(_PMV_WINDOWS, ventilation_control=2, **_PMV_OPENING_FACTOR)


def _mixed_mode(arguments):
    """The arguments of the mixed mode among those of the function of an index."""
    from accim.sim import pmv_mixed_mode as mm

    return {name: arguments[name] for name in ('mixed_mode', *mm.ARGUMENTS) if name in arguments}


def test_the_mixed_mode_of_the_pmv_setpoints_in_the_form(tmp_path):
    import warnings

    from accim.sim import apmv as apmv_module
    from accim.sim import pmv_mixed_mode as mm

    (tmp_path / 'model.idf').write_text('')
    # The fields of the tab are the arguments of the mixed mode (since 2026-12-24), with their defaults: what decides
    # when the windows open (since 2026-12-28) and how much they open (since 2026-12-29), from their lists, and the
    # numbers
    assert ['mixed_mode_control', 'ventilation_control', *forms.PMV_MIXED_MODE_FIELDS] == list(mm.ARGUMENTS)
    assert forms.APMV_DEFAULTS['mixed_mode'] is False
    assert forms.APMV_DEFAULTS['mixed_mode_control'] == mm.DEFAULTS['mixed_mode_control'] == 'default'
    assert int(forms.APMV_DEFAULTS['ventilation_control']) == mm.DEFAULTS['ventilation_control'] == 4
    assert tuple(forms.PMV_VENTILATION_CONTROLS) == mm.VENTILATION_CONTROLS
    for name in forms.PMV_MIXED_MODE_FIELDS:
        assert float(forms.APMV_DEFAULTS[name]) == mm.DEFAULTS[name], name
    assert forms.PMV_OPENING_FACTOR_FIELDS == tuple(_PMV_OPENING_FACTOR)
    assert {'MIXED_MODE_CONTROLS', 'PMV_MIXED_MODE_FIELDS', 'PMV_OPENING_FACTOR_FIELDS', 'PMV_VENTILATION_CONTROLS',
            'pmv_mixed_mode_arguments'} <= set(forms.__all__)
    # Without its box, the function of the index is called as before, whatever the fields of mixed mode say
    form = _apmv_form(tmp_path, max_wind_speed='x', mixed_mode_control='rule', ventilation_control='2')
    assert forms.pmv_mixed_mode_arguments(form) == {}
    assert forms.apmv_arguments(form) == forms.apmv_arguments(_apmv_form(tmp_path))
    assert _mixed_mode(forms.apmv_arguments(form)['apmv']) == {}
    # With it, the arguments of the windows ('default' is not given). The defaults of the form are those of the function
    # of each index
    for index, function in forms.PMV_INDEX_FUNCTIONS.items():
        form = _apmv_form(tmp_path, index=index, mixed_mode=True)
        apmv = forms.apmv_arguments(form)['apmv']
        assert _mixed_mode(apmv) == _PMV_WINDOWS, index
        assert {name: value for name, value in apmv.items() if name not in _PMV_WINDOWS} == forms.apmv_arguments(
            _apmv_form(tmp_path, index=index))['apmv']
        parameters = inspect.signature(getattr(apmv_module, function)).parameters
        assert parameters['mixed_mode'].default is False
        assert {name: parameters[name].default for name in mm.DEFAULTS} == mm.DEFAULTS, index
        with warnings.catch_warnings():
            warnings.simplefilter('error')
            mm.check_call(True, {name: value for name, value in apmv.items() if name in mm.DEFAULTS}, ['Zone1'])
    # The rule, ventilation control 2 (its code as a number: a form that was saved with it keeps it) and the numbers of
    # the fields
    form = _apmv_form(tmp_path, mixed_mode=True, mixed_mode_control='rule', ventilation_control='2',
                      ventilation_setpoint_offset=' -0.1 ', min_outdoor_temp='12', max_wind_speed='6',
                      opening_factor_max_temp_diff='8', opening_factor_min_temp_diff='2', min_opening_factor='1')
    expected = dict(mixed_mode=True, mixed_mode_control='rule', ventilation_control=2, ventilation_setpoint_offset=-0.1,
                    min_outdoor_temp=12, max_wind_speed=6, opening_factor_max_temp_diff=8,
                    opening_factor_min_temp_diff=2, min_opening_factor=1)
    assert forms.pmv_mixed_mode_arguments(form) == expected
    assert _mixed_mode(forms.apmv_arguments(form)['apmv']) == expected
    # With the automatic opening, without the numbers of the opening factor, which it does not use: the window disables
    # their fields, so nothing is said of them
    form = dict(form, ventilation_control='4', min_opening_factor='x')
    expected = {name: value for name, value in dict(expected, ventilation_control=4).items()
                if name not in _PMV_OPENING_FACTOR}
    assert _mixed_mode(forms.apmv_arguments(form)['apmv']) == expected
    # A form with numbers (not the texts of the window): 0 is a value, not an empty field
    assert forms.pmv_mixed_mode_arguments(dict(form, max_wind_speed=0)) == dict(expected, max_wind_speed=0)
    assert forms.pmv_mixed_mode_arguments(
        dict(form, ventilation_control=2, min_opening_factor=0))['min_opening_factor'] == 0
    # A form of a program without the fields takes their defaults
    assert forms.pmv_mixed_mode_arguments({'mixed_mode': True}) == _PMV_WINDOWS
    assert forms.pmv_mixed_mode_arguments({'mixed_mode': True, 'ventilation_control': ''}) == _PMV_WINDOWS
    assert forms.pmv_mixed_mode_arguments({}) == {}
    # ... but a session with the mixed mode that was saved before the form had its ventilation control (2026-12-24 to
    # 2026-12-28) had 2, and keeps it
    saved = {'mixed_mode': True, 'min_opening_factor': '0.5'}
    assert forms.current_names(saved) == dict(saved, ventilation_control='2')
    for state in (dict(saved, ventilation_control='4'), dict(saved, mixed_mode=False), {'min_opening_factor': '0.5'}):
        assert forms.current_names(state) == state


@pytest.mark.parametrize('values, message', [
    (dict(mixed_mode=True, mixed_mode_control='trial_and_lock'),
     r"mixed_mode_control must be 'default' or 'rule' .*, not 'trial_and_lock'"),
    (dict(mixed_mode=True, ventilation_control='0'), r'ventilation_control must be 2 .* or 4 .*, not 0'),
    (dict(mixed_mode=True, ventilation_control='all'), "ventilation_control: 'all' is not a number"),
    (dict(mixed_mode=True, max_wind_speed=''), 'max_wind_speed: enter a number'),
    (dict(mixed_mode=True, min_outdoor_temp='cold'), "min_outdoor_temp: 'cold' is not a number"),
    (dict(mixed_mode=True, ventilation_setpoint_offset='nan'), "ventilation_setpoint_offset: 'nan' is not a number"),
    (dict(mixed_mode=True, max_wind_speed='-1'), 'max_wind_speed must be 0 or more, not -1'),
    (dict(mixed_mode=True, ventilation_control='2', opening_factor_min_temp_diff='-1'),
     'opening_factor_min_temp_diff must be 0 or more'),
    (dict(mixed_mode=True, ventilation_control='2', min_opening_factor='1.5'),
     'min_opening_factor must be 1 or less, not 1.5'),
    (dict(mixed_mode=True, ventilation_control='2', opening_factor_max_temp_diff='0.5'),
     r'opening_factor_max_temp_diff \(0.5\) must not be below opening_factor_min_temp_diff \(1\)'),
])
def test_wrong_values_of_the_mixed_mode_of_the_pmv_setpoints(tmp_path, values, message):
    (tmp_path / 'model.idf').write_text('')
    with pytest.raises(FormError, match=message):
        forms.apmv_arguments(_apmv_form(tmp_path, **values))


def test_arguments_of_rename_epw_files(tmp_path):
    for name in ('a.epw', 'b.epw'):
        (tmp_path / name).write_text('')
    form = dict(forms.RENAME_EPWS_DEFAULTS, folder=str(tmp_path), epws=['a.epw'],
                cities='seville = Sevilla\n\nmad = Madrid', countries='Spain = Sevilla, Madrid')

    assert forms.rename_epws_arguments(form) == dict(
        epw_files=['a.epw'], rename_city_dict={'seville': 'Sevilla', 'mad': 'Madrid'},
        country_to_city_dict={'Spain': ['Sevilla', 'Madrid']}, confirm_renaming=True, confirm_deletion=False)
    arguments = forms.rename_epws_arguments(dict(form, cities='', countries='\n', delete_originals=True))
    assert arguments['rename_city_dict'] is None and arguments['country_to_city_dict'] is None
    assert arguments['confirm_deletion'] is True
    # The folder of the copies and the files that they replace, if they are given
    arguments = forms.rename_epws_arguments(dict(form, output_dir=' renamed ', overwrite=True))
    assert arguments['output_dir'] == 'renamed' and arguments['overwrite'] is True
    for values, message in [(dict(epws=[]), 'select at least one EPW'), (dict(epws=['c.epw']), 'not in the folder'),
                            (dict(output_dir='b.epw'), 'output_dir: b.epw is a file'),
                            (dict(cities='Sevilla'), 'write each line as key = value'),
                            (dict(cities='seville = A\nseville = B'), "'seville' is given twice")]:
        with pytest.raises(FormError, match=message):
            forms.rename_epws_arguments(dict(form, **values))


def _hook_form(folder, **values):
    return dict(dict(forms.HOOK_SETPOINT_DEFAULTS, folder=str(folder), idf='model[x.idf'), **values)


def test_arguments_of_the_setpoints_of_the_hooks(tmp_path):
    from accim.sim import comfort_hooks

    (tmp_path / 'model[x.idf').write_text('')

    # The form as it opens: the setpoints of the ATHB with the defaults of its function (no argument)
    assert forms.hook_setpoints_arguments(_hook_form(tmp_path)) == dict(
        idf='model[x.idf', output_idf='model[x_ATHB.idf', setpoints='athb', energyplus_version='auto', hook={},
        occupant_outputs=False)
    arguments = forms.hook_setpoints_arguments(_hook_form(
        tmp_path, cooling_setpoint='0.4', heating_setpoint='-0.3', met='people', clo='0.7', air_speed=' ',
        temperature_range='12, 32', max_iterations='30', output_frequencies=['hourly', 'timestep'],
        occupant_outputs=True, tsv_limit='0.7', tr_mode='zone', ems_fallback=True, output_idf='new.idf'))
    assert arguments['output_idf'] == 'new.idf' and arguments['occupant_outputs'] is True
    # The fields of the other functions are left out (tsv_limit, tr_mode, ems_fallback); 'people' is None
    assert arguments['hook'] == dict(athb_cooling_setpoint=0.4, athb_heating_setpoint=-0.3, met=None, clo=0.7,
                                     temperature_range=(12, 32), max_iterations=30,
                                     output_frequencies=['timestep', 'hourly'])
    assert forms.hook_setpoints_arguments(_hook_form(tmp_path, clo='Adaptive'))['hook'] == {'clo': 'adaptive'}
    # Each function, with the names of its arguments
    arguments = forms.hook_setpoints_arguments(_hook_form(
        tmp_path, setpoints='set', cooling_setpoint='28', heating_setpoint='20', method='bisection', tr_mode='zone',
        position='sitting', air_speed_heating='0.1', clo='people', relative_air_speed=False, tsv_limit='0.7'))
    assert arguments['output_idf'] == 'model[x_SET.idf'
    assert arguments['hook'] == dict(set_cooling_setpoint=28, set_heating_setpoint=20, clo=None, air_speed_heating=0.1,
                                     position='sitting', tr_mode='zone', method='bisection')
    # Its fallback of the EMS (since 2026-12-10), with the fields of its relaxation and of its slope
    arguments = forms.hook_setpoints_arguments(_hook_form(
        tmp_path, setpoints='set', cooling_setpoint='28', heating_setpoint='20', method='bisection', tr_mode='zone',
        ems_fallback=True, ems_slope='0.8'))
    assert arguments['hook'] == dict(set_cooling_setpoint=28, set_heating_setpoint=20, tr_mode='zone',
                                     method='bisection', ems_fallback=True, ems_slope=0.8)
    arguments = forms.hook_setpoints_arguments(_hook_form(
        tmp_path, setpoints='sun2026', comfort_mode='2', category='90', set_offset='2.5', ems_fallback=True,
        ems_relaxation='0.4', cooling_setpoint='0.3', met='1.2'))
    assert arguments['output_idf'] == 'model[x_Sun2026.idf'
    assert arguments['hook'] == dict(comfort_mode=2, category=90, set_offset=2.5, ems_fallback=True, ems_relaxation=0.4)
    arguments = forms.hook_setpoints_arguments(_hook_form(tmp_path, setpoints='pmv', cooling_setpoint='0.7',
                                                          relative_air_speed=False))
    assert arguments['output_idf'] == 'model[x_PMVhook.idf'
    assert arguments['hook'] == dict(pmv_cooling_setpoint=0.7, relative_air_speed=False)
    # The form has all the arguments of each function, and its boxes open as their defaults
    for setpoints, function in forms.HOOK_SETPOINT_FUNCTIONS.items():
        parameters = inspect.signature(getattr(comfort_hooks, function)).parameters
        fields = forms.HOOK_SETPOINT_PARAMETERS[setpoints]
        assert set(fields) <= set(forms.HOOK_SETPOINT_FIELDS) | set(forms.HOOK_SETPOINT_OPTIONS)
        assert ({forms.hook_setpoint_argument(setpoints, field) for field in fields}
                | {'building', 'output_frequencies'}) == set(parameters), setpoints
        for name in forms.HOOK_SETPOINT_OPTIONS:
            if name in fields:
                assert parameters[name].default is forms.HOOK_SETPOINT_DEFAULTS[name]
        assert set(forms.HOOK_SETPOINT_NAMES) == set(forms.HOOK_SETPOINT_DESCRIPTIONS) == set(
            forms.HOOK_SETPOINT_FUNCTIONS)
    # The defaults that the empty fields leave, for the note of the form
    assert forms.hook_setpoint_defaults('athb') == {
        'cooling_setpoint': '0.5', 'heating_setpoint': '-0.5', 'met': '1.1', 'clo': 'adaptive', 'air_speed': '0.1',
        'tolerance_k': '0.1', 'max_iterations': '20', 'temperature_range': '10 30'}
    assert forms.hook_setpoint_defaults('set') == {'tr_mode': 'equal_air', 'method': 'table', 'tolerance_k': '0.1',
                                                   'max_iterations': '20'}
    assert forms.hook_setpoint_defaults('sun2026') == {'comfort_mode': '1', 'category': '80', 'tr_mode': 'zone',
                                                       'tolerance_k': '0.05', 'max_iterations': '20'}
    assert forms.hook_setpoint_defaults('pmv') == {'cooling_setpoint': '0.5', 'heating_setpoint': '-0.5',
                                                   'tr_mode': 'zone', 'tolerance_k': '0.05', 'max_iterations': '20'}


@pytest.mark.parametrize('values, message', [
    (dict(idf=''), 'idf: choose the IDF with the ACCIS'),
    (dict(idf='other.idf'), "'other.idf' is not in the folder"),
    (dict(output_idf='model[x.idf'), 'must differ from that of the IDF with the ACCIS'),
    (dict(output_idf='new.txt'), 'enter the name of an IDF file'),
    (dict(setpoints='fanger'), 'setpoints: choose one of'),
    (dict(energyplus_version='1.0'), 'energyplus_version: choose one of'),
    (dict(cooling_setpoint='high'), "cooling_setpoint: 'high' is not a number"),
    (dict(met='schedule'), "met: 'schedule' is not a number"),
    (dict(setpoints='set', cooling_setpoint='28', heating_setpoint='20', clo='adaptive'),
     "clo: 'adaptive' is not a number"),
    (dict(setpoints='set', cooling_setpoint='28'), r'heating_setpoint: enter a number \(the setpoints of the SET'),
    (dict(temperature_range='10'), 'temperature_range: enter the lowest and the highest temperature'),
    (dict(temperature_range='30 10'), 'temperature_range: enter the lowest and the highest temperature'),
    (dict(max_iterations='2.5'), 'max_iterations: enter a whole number greater than 0'),
    (dict(setpoints='sun2026', comfort_mode='3'), 'comfort_mode: choose one of'),
    (dict(setpoints='sun2026', ems_slope='1.2'), 'ems_slope: it is of the fallback of the EMS'),
    (dict(setpoints='set', cooling_setpoint='28', heating_setpoint='20', ems_relaxation='0.4'),
     'ems_relaxation: it is of the fallback of the EMS'),
])
def test_wrong_arguments_of_the_setpoints_of_the_hooks(tmp_path, values, message):
    (tmp_path / 'model[x.idf').write_text('')
    with pytest.raises(FormError, match=message):
        forms.hook_setpoints_arguments(_hook_form(tmp_path, **values))


def test_arguments_of_table(tmp_path):
    for name in ('model.idf', 'model[CS_INT EN16798[CA_3.idf', 'model[CS_INT EN16798[CA_3[Seville.csv',
                 'model[CS_INT EN16798[CA_3[SevilleTable.csv', 'model[CS_INT EN16798[CA_3[SevilleMeter.csv',
                 'model[CS_INT EN16798[CA_3[SevilleSsz.csv', 'notes.csv'):
        (tmp_path / name).write_text('')
    form = dict(forms.TABLE_DEFAULTS, folder=str(tmp_path), idf_path='model.idf',
                level_excluded_zones='Zone1, Zone2')

    assert forms.simulation_csvs(tmp_path) == ['model[CS_INT EN16798[CA_3[Seville.csv']
    assert forms.idf_files(tmp_path) == ['model.idf', 'model[CS_INT EN16798[CA_3.idf']
    assert forms.table_arguments(form) == dict(table=dict(
        datasets=['model[CS_INT EN16798[CA_3[Seville.csv'], source_frequency='hourly', frequency='runperiod',
        frequency_agg_func='sum', standard_outputs=True, level=['building'], level_agg_func=['sum'],
        level_excluded_zones=['Zone1', 'Zone2'], split_epw_names=False, idf_path='model.idf'), type_of_table='all')
    for values, message in [(dict(idf_path=''), 'idf_path: choose an IDF'),
                            (dict(source_frequency='daily', frequency='hourly'), 'cannot be shorter'),
                            (dict(level=[]), 'level: check'), (dict(level_agg_func=[]), 'level_agg_func: check'),
                            (dict(type_of_table='mine'), 'type_of_table: choose one of')]:
        with pytest.raises(FormError, match=message):
            forms.table_arguments(dict(form, **values))
    (tmp_path / 'empty').mkdir()
    with pytest.raises(FormError, match='no CSV files of simulations'):
        forms.table_arguments(dict(form, folder=str(tmp_path / 'empty')))


def test_the_new_arguments_of_table_in_its_form(tmp_path):
    from accim.data.postprocessing.main import Table

    for name in ('model.idf', 'model[CS_INT EN16798[CA_3[Seville.csv'):
        (tmp_path / name).write_text('')
    form = dict(forms.TABLE_DEFAULTS, folder=str(tmp_path), idf_path='model.idf')
    halved, whole = list(forms.HALVED_FLOOR_AREAS)[1:]

    table = forms.table_arguments(dict(form, halved_floor_areas=halved, sizing_periods=True,
                                       block_zone_hierarchy='Block1 = Core, North zone; Block2 = Attic'))['table']
    assert table['halved_floor_areas'] is True and table['sizing_periods'] is True
    assert table['block_zone_hierarchy'] == {'Block1': ['Core', 'North zone'], 'Block2': ['Attic']}
    assert forms.table_arguments(dict(form, halved_floor_areas=whole))['table']['halved_floor_areas'] is False
    assert set(table) <= set(inspect.signature(Table.__init__).parameters)
    for values, message in [(dict(block_zone_hierarchy='Core'), 'block_zone_hierarchy: write each line as key'),
                            (dict(block_zone_hierarchy='Block1 = ,'), 'give the zones of Block1'),
                            (dict(halved_floor_areas='maybe'), 'halved_floor_areas: choose one of')]:
        with pytest.raises(FormError, match=message):
            forms.table_arguments(dict(form, **values))


def test_the_long_term_discomfort_indicators_of_the_table_form(tmp_path):
    for name in ('model.idf', 'model[CS_INT EN16798[CA_3[Seville.csv'):
        (tmp_path / name).write_text('')
    form = dict(forms.TABLE_DEFAULTS, folder=str(tmp_path), idf_path='model.idf')
    # Not by default (the arguments of Table are those of before)
    assert 'long_term_indicators' not in forms.table_arguments(form)['table']
    table = forms.table_arguments(dict(form, frequency='hourly', long_term_indicators=True))['table']
    assert table['long_term_indicators'] is True and table['frequency'] == 'hourly'
    with pytest.raises(FormError, match="long_term_indicators: the indicators need a table of timesteps or hours"):
        forms.table_arguments(dict(form, long_term_indicators=True))


def test_the_indoor_adaptation_indicators_of_the_table_form(tmp_path):
    for name in ('model.idf', 'model[CS_INT EN16798[CA_3[Seville.csv'):
        (tmp_path / name).write_text('')
    form = dict(forms.TABLE_DEFAULTS, folder=str(tmp_path), idf_path='model.idf')
    # Not by default (the arguments of Table are those of before)
    assert forms.TABLE_DEFAULTS['indoor_adaptation_indicators'] is False
    assert 'indoor_adaptation_indicators' not in forms.table_arguments(form)['table']
    table = forms.table_arguments(dict(form, frequency='timestep', source_frequency='timestep',
                                       indoor_adaptation_indicators=True))['table']
    assert table['indoor_adaptation_indicators'] is True and table['frequency'] == 'timestep'
    with pytest.raises(FormError, match="indoor_adaptation_indicators: the indicators need a table of timesteps or "
                                        "hours"):
        forms.table_arguments(dict(form, indoor_adaptation_indicators=True))


def test_arguments_of_the_figures():
    form = dict(forms.TABLE_DEFAULTS, vars_to_gather_rows=['ComfMod'], vars_to_gather_cols=['EPW'],
                data_on_x_axis='RMOT (C)', data_on_y_main_axis=['Cooling (kWh/m2)', 'Heating (kWh/m2)'],
                y_axis_label='Energy (kWh/m2)')

    assert forms.figure_arguments(form) == dict(figure_type='scatter', kwargs=dict(
        vars_to_gather_rows=['ComfMod'], vars_to_gather_cols=['EPW'],
        data_on_y_main_axis=[['Energy (kWh/m2)', ['Cooling (kWh/m2)', 'Heating (kWh/m2)']]],
        colorlist_y_main_axis=[['Energy (kWh/m2)', ['tab:blue', 'tab:orange']]], figname='accim_figure', figsize=4,
        ratio_height_to_width=0.75, dpi=150, show=False, data_on_x_axis='RMOT (C)', supxlabel='RMOT (C)'))
    time_plot = forms.figure_arguments(dict(form, figure_type='time', data_on_x_axis='', figsize='6.5',
                                            table_frequency='monthly'))
    assert time_plot['figure_type'] == 'time' and 'data_on_x_axis' not in time_plot['kwargs']
    assert (time_plot['kwargs']['figsize'], time_plot['kwargs']['ratio_height_to_width']) == (6.5, 0.5)
    for values, message in [(dict(vars_to_gather_rows=[]), 'select at least one variable'),
                            (dict(vars_to_gather_cols=['ComfMod']), 'cannot be in the rows and the columns'),
                            (dict(data_on_y_main_axis=[]), 'select at least one column for the y axis'),
                            (dict(data_on_x_axis=''), 'choose the column of the x axis'),
                            (dict(figname='a/b'), 'figname'), (dict(dpi='20'), 'at least 50'),
                            (dict(figsize='0.5'), 'figsize'),
                            (dict(figure_type='time', table_frequency='runperiod'), 'the time plot needs')]:
        with pytest.raises(FormError, match=message):
            forms.figure_arguments(dict(form, **values))
    # More columns than colours: the colours repeat
    many = forms.figure_arguments(dict(form, data_on_y_main_axis=[f'c{i}' for i in range(12)]))
    assert many['kwargs']['colorlist_y_main_axis'][0][1][10:] == ['tab:blue', 'tab:orange']


def test_values_of_the_parameters():
    assert forms.parse_parameter_values('1, 2 3', 'comfort_standard') == [1, 2, 3]
    assert forms.parse_parameter_values('0.2 to 0.6', 'custom_slope') == (0.2, 0.6)
    for text, message in [('0.6 to 0.2', 'from a lower to a higher value'), ('1, 1', 'an option is repeated'),
                          ('', 'enter at least one number'), ('a to b', "'a' is not a number")]:
        with pytest.raises(FormError, match=message):
            forms.parse_parameter_values(text, 'x')


def test_the_parameters_of_the_form_are_those_of_the_parametric_module():
    # The parametric module (it needs besos)
    pytest.importorskip('besos')
    from accim.parametric_and_optimisation import params_dicts

    assert list(forms.PREDEFINED_MODEL_PARAMETERS) == list(params_dicts.accim_predef_model_params)
    assert list(forms.CUSTOM_MODEL_PARAMETERS) == list(params_dicts.accim_custom_model_params)


def _parametric_form(folder, **values):
    for name in ('model.idf', 'a.epw', 'b.epw'):
        (Path(folder) / name).write_text('')
    return dict(dict(forms.PARAMETRIC_DEFAULTS, folder=str(folder), idf='model.idf', epws=['a.epw', 'b.epw'],
                     parameters=[('comfort_standard', '1, 2'), ('category', '1 2 3')]), **values)


def test_arguments_of_the_parametric_study(tmp_path):
    arguments = forms.parametric_arguments(_parametric_form(tmp_path))

    assert arguments == dict(idf='model.idf', epws=['a.epw', 'b.epw'], parameters_type='accim predefined model',
                             script_type='vrf_mm',
                             accis_params_dict={'comfort_standard': [1, 2], 'category': [1, 2, 3]},
                             sampling='full set', samples=0, meters=['Heating:Electricity', 'Cooling:Electricity'],
                             processes=2, out_dir='gui_parametric_results', existing_hvac={})
    assert forms.parametric_simulation_count(arguments) == 2 * 3 * 2
    custom = forms.parametric_arguments(_parametric_form(
        tmp_path, parameters_type='accim custom model', sampling='lhs', samples='8',
        parameters=[('custom_slope', '0.2 to 0.6'), ('custom_offset', '2 to 4')]))
    assert custom['accis_params_dict'] == {'custom_slope': (0.2, 0.6), 'custom_offset': (2, 4)}
    assert forms.parametric_simulation_count(custom) == 8 * 2


def test_the_parametric_study_with_the_existing_hvac_systems(tmp_path):
    arguments = forms.parametric_arguments(_parametric_form(
        tmp_path, script_type='ex_ac', existing_hvac_ideal_loads_backup=True,
        existing_hvac_availability_schedule='On 24/7'))

    assert arguments['existing_hvac'] == dict(
        existing_hvac_operative_temperature_control=True, existing_hvac_radiant_setpoints=True,
        existing_hvac_widen_outdoor_temperature_limits=False, existing_hvac_ideal_loads_backup=True,
        existing_hvac_availability_schedule='On 24/7')


@pytest.mark.parametrize('values, message', [
    (dict(parameters=[]), 'add at least one parameter'),
    (dict(parameters=[('ComfStand', '1, 2')]), "'ComfStand' is not a parameter of the accim predefined model"),
    (dict(parameters=[('category', '1'), ('category', '2')]), 'category is given twice'),
    (dict(parameters=[('category', '1 to 3')]), 'the full set needs options'),
    (dict(sampling='lhs', parameters=[('category', '1 to 3')]), 'the predefined models need options'),
    (dict(parameters_type='accim custom model', sampling='lhs', parameters=[('custom_slope', '0.3, 0.4')]),
     'needs ranges'),
    (dict(parameters_type='accim custom model', sampling='lhs', samples='0',
          parameters=[('custom_slope', '0.2 to 0.4')]), 'samples: enter a whole number'),
    (dict(epws=[]), 'select at least one EPW'),
    (dict(meters=' , '), 'enter at least one meter'),
    (dict(out_dir='C:/results'), 'out_dir'),
    (dict(out_dir='.'), 'out_dir: enter the name of a folder'),
    (dict(out_dir='..'), 'out_dir: enter the name of a folder'),
    (dict(processes='0'), 'processes'),
    (dict(script_type='ex_ac', existing_hvac_availability_schedule='On, 24/7'), 'existing_hvac_availability_schedule'),
])
def test_wrong_arguments_of_the_parametric_study(tmp_path, values, message):
    with pytest.raises(FormError, match=message):
        forms.parametric_arguments(_parametric_form(tmp_path, **values))


def test_the_parameters_of_the_setpoints_of_the_hooks_are_those_of_the_parametric_module():
    # The parametric module (it needs besos)
    pytest.importorskip('besos')
    from accim.parametric_and_optimisation import params_dicts, set_setpoints

    assert list(forms.HOOK_ACCIS_PARAMETERS) == list(params_dicts.hook_accis_params)
    assert list(forms.PEOPLE_INPUT_PARAMETERS) == list(params_dicts.people_inputs_params)
    assert list(forms.SET_SETPOINTS_PARAMETERS) == list(params_dicts.set_setpoints_params)
    assert list(forms.SUN2026_SETPOINTS_PARAMETERS) == list(params_dicts.sun2026_setpoints_params)
    assert list(forms.ATHB_SETPOINTS_PARAMETERS) == list(params_dicts.athb_setpoints_params)
    assert list(forms.PMV_HOOK_SETPOINTS_PARAMETERS) == list(params_dicts.pmv_hook_setpoints_params)
    # The parameters types of the setpoints of a hook follow those of the models of accim, with the functions that
    # prepare their models
    assert list(forms.PARAMETRIC_HOOK_SETPOINTS) == list(set_setpoints.SET_PARAMETERS_TYPES)
    assert list(forms.PARAMETERS_TYPES) == ['accim predefined model', 'accim custom model',
                                            *set_setpoints.SET_PARAMETERS_TYPES]
    for parameters_type, setpoints in forms.PARAMETRIC_HOOK_SETPOINTS.items():
        assert forms.HOOK_SETPOINT_FUNCTIONS[setpoints] == set_setpoints.SET_PARAMETERS_TYPES[parameters_type][0]
        # The simulation takes the arguments of all the fields of the function in the form
        arguments = {forms.hook_setpoint_argument(setpoints, field): None
                     for field in forms.HOOK_SETPOINT_PARAMETERS[setpoints]}
        assert set_setpoints.check_setpoints_arguments(parameters_type, arguments) == arguments
    # The parameters that take some values only, and their values
    assert tuple(forms._OPTIONS_ONLY_PARAMETERS) == set_setpoints._OPTIONS_ONLY
    assert forms._options_only_values('tsv_limit') == [0.5, 0.7, 1.0]
    # The pairs of setpoints, whose heating one must be lower than the cooling one
    assert forms._SETPOINT_PAIR_PARAMETERS == tuple(pair for pair, _, _ in set_setpoints._SETPOINT_PAIRS)
    for heating, cooling in forms._SETPOINT_PAIR_PARAMETERS:
        assert any(heating in names and cooling in names for names in forms.PARAMETERS_TYPES.values())
    assert {'ATHB_SETPOINTS_PARAMETERS', 'HOOK_ACCIS_PARAMETERS', 'PARAMETRIC_HOOK_SETPOINTS',
            'PEOPLE_INPUT_PARAMETERS', 'PMV_HOOK_SETPOINTS_PARAMETERS', 'SET_SETPOINTS_PARAMETERS',
            'SUN2026_SETPOINTS_PARAMETERS'} <= set(forms.__all__)


def test_arguments_of_the_parametric_study_of_the_setpoints_of_the_hooks(tmp_path):
    # The setpoints of the SET: the arguments of apply_set_setpoints are those of the fields of its function in the
    # form (those of the other functions, such as tsv_limit, are left out), the values that the parameters do not
    # change
    arguments = forms.parametric_arguments(_parametric_form(
        tmp_path, parameters_type='set setpoints', script_type='vrf_ac',
        parameters=[('set_cooling_setpoint', '26, 27, 28'), ('set_clo', '0.5 0.7')],
        cooling_setpoint='27', heating_setpoint='21', met='1.1', clo='0.5', air_speed='0.1', tsv_limit='0.7',
        comfort_mode='2'))
    assert arguments == dict(
        idf='model.idf', epws=['a.epw', 'b.epw'], parameters_type='set setpoints', script_type='vrf_ac',
        accis_params_dict={'set_cooling_setpoint': [26, 27, 28], 'set_clo': [0.5, 0.7]}, sampling='full set',
        samples=0, meters=['Heating:Electricity', 'Cooling:Electricity'], processes=2,
        out_dir='gui_parametric_results', existing_hvac={},
        setpoints_arguments=dict(set_cooling_setpoint=27, set_heating_setpoint=21, met=1.1, clo=0.5, air_speed=0.1))
    assert forms.parametric_simulation_count(arguments) == 3 * 2 * 2
    # Their midpoint and the width of their band as ranges of a Latin hypercube sample, with the hook that reads the
    # occupants from the People objects ('people') and the fallback of the EMS
    lhs = forms.parametric_arguments(_parametric_form(
        tmp_path, parameters_type='set setpoints', sampling='lhs', samples='6',
        parameters=[('set_midpoint', '22 to 26'), ('set_band', '2 to 8')], cooling_setpoint='27',
        heating_setpoint='21', met='people', method='bisection', tr_mode='zone', ems_fallback=True, ems_slope='0.8'))
    assert lhs['accis_params_dict'] == {'set_midpoint': (22, 26), 'set_band': (2, 8)}
    assert lhs['setpoints_arguments'] == dict(set_cooling_setpoint=27, set_heating_setpoint=21, met=None,
                                              tr_mode='zone', method='bisection', ems_fallback=True, ems_slope=0.8)
    assert forms.parametric_simulation_count(lhs) == 6 * 2
    # The ranges of both setpoints, when they do not overlap
    lhs = forms.parametric_arguments(_parametric_form(
        tmp_path, parameters_type='set setpoints', sampling='lhs', samples='6',
        parameters=[('set_heating_setpoint', '18 to 21.5'), ('set_cooling_setpoint', '22 to 28')],
        cooling_setpoint='27', heating_setpoint='21'))
    assert lhs['accis_params_dict'] == {'set_heating_setpoint': (18, 21.5), 'set_cooling_setpoint': (22, 28)}
    # Their options can overlap: the full set leaves out the combinations whose setpoints cross each other
    full = forms.parametric_arguments(_parametric_form(
        tmp_path, parameters_type='set setpoints', cooling_setpoint='27', heating_setpoint='21',
        parameters=[('set_heating_setpoint', '20, 24'), ('set_cooling_setpoint', '22, 26')]))
    assert forms.parametric_simulation_count(full) == 2 * 2 * 2
    # Comfort standard 24 needs no arguments (the defaults of its function); tsv_limit takes its three values
    sun2026 = forms.parametric_arguments(_parametric_form(
        tmp_path, parameters_type='sun2026 setpoints', parameters=[('tsv_limit', '0.5, 0.7, 1.0')]))
    assert sun2026['setpoints_arguments'] == {} and sun2026['accis_params_dict'] == {'tsv_limit': [0.5, 0.7, 1.0]}
    sun2026 = forms.parametric_arguments(_parametric_form(
        tmp_path, parameters_type='sun2026 setpoints', sampling='lhs', samples='4',
        parameters=[('set_offset', '1 to 5')], comfort_mode='2', set_offset='2', ems_fallback=True,
        cooling_setpoint='27', met='1.2'))
    assert sun2026['setpoints_arguments'] == dict(comfort_mode=2, set_offset=2, ems_fallback=True)
    # The setpoints of the ATHB and those of the PMV of the hook, with the names of the arguments of their functions
    athb = forms.parametric_arguments(_parametric_form(
        tmp_path, parameters_type='athb setpoints', parameters=[('athb_cooling_setpoint', '0.3, 0.5')],
        heating_setpoint='-0.4', met='1.2', clo='adaptive', temperature_range='12 32', relative_air_speed=False))
    assert athb['setpoints_arguments'] == dict(athb_heating_setpoint=-0.4, met=1.2, clo='adaptive',
                                               temperature_range=(12, 32))
    pmv = forms.parametric_arguments(_parametric_form(
        tmp_path, parameters_type='pmv hook setpoints',
        parameters=[('pmv_hook_cooling_setpoint', '0.5, 0.7'), ('clothing_insulation', '0.5, 0.7')],
        heating_setpoint='-0.7', relative_air_speed=False, ems_fallback=True))
    assert pmv['setpoints_arguments'] == dict(pmv_heating_setpoint=-0.7, relative_air_speed=False)
    # The parameters types of the models of accim have no arguments of a hook, whatever its fields have
    assert 'setpoints_arguments' not in forms.parametric_arguments(_parametric_form(tmp_path, cooling_setpoint='27'))
    assert 'setpoints_arguments' not in forms.parametric_arguments(_parametric_form(
        tmp_path, parameters_type='accim custom model', parameters=[('custom_slope', '0.3, 0.4')], met='x'))
    # The form opens with the fields of the setpoints of a hook empty, and its boxes as those of their form
    assert all(forms.PARAMETRIC_DEFAULTS[name] == '' for name in forms.HOOK_SETPOINT_FIELDS)
    assert {name: forms.PARAMETRIC_DEFAULTS[name] for name in forms.HOOK_SETPOINT_OPTIONS} == {
        name: forms.HOOK_SETPOINT_DEFAULTS[name] for name in forms.HOOK_SETPOINT_OPTIONS}


@pytest.mark.parametrize('values, message', [
    (dict(parameters_type='set setpoints', parameters=[('set_clo', '0.5, 0.7')]),
     r'cooling_setpoint: enter a number \(the setpoints of the SET have no default\)'),
    (dict(parameters_type='set setpoints', cooling_setpoint='27', parameters=[('set_clo', '0.5, 0.7')]),
     r'heating_setpoint: enter a number \(the setpoints of the SET have no default\)'),
    (dict(parameters_type='set setpoints', cooling_setpoint='27', heating_setpoint='21',
          parameters=[('tsv_limit', '0.5, 1')]), "'tsv_limit' is not a parameter of the set setpoints"),
    (dict(parameters_type='set setpoints', cooling_setpoint='27', heating_setpoint='21', ems_relaxation='0.4',
          parameters=[('set_clo', '0.5, 0.7')]), 'ems_relaxation: it is of the fallback of the EMS'),
    (dict(parameters_type='sun2026 setpoints', parameters=[('tsv_limit', '0.5, 0.8, 0.9')]),
     r'tsv_limit takes the values 0\.5, 0\.7 and 1\.0 only, not 0\.8, 0\.9'),
    (dict(parameters_type='sun2026 setpoints', sampling='lhs', parameters=[('tsv_limit', '0.5 to 1')]),
     r'tsv_limit takes some values only \(0\.5, 0\.7 and 1\.0\), so it needs options \(the full set\)'),
    (dict(parameters_type='sun2026 setpoints', sampling='lhs', parameters=[('set_offset', '1, 2')]), 'needs ranges'),
    (dict(parameters_type='set setpoints', sampling='lhs', cooling_setpoint='27', heating_setpoint='21',
          parameters=[('set_heating_setpoint', '18 to 23.5'), ('set_cooling_setpoint', '22 to 28')]),
     r'the ranges of set_heating_setpoint \(18 to 23\.5\) and of set_cooling_setpoint \(22 to 28\) overlap, and '
     r'the heating setpoint must be lower than the cooling one in each simulation: give ranges that do not overlap, '
     r'or the parameters set_midpoint and set_band, which cannot cross each other\.$'),
    (dict(parameters_type='athb setpoints', sampling='lhs',
          parameters=[('athb_cooling_setpoint', '0 to 0.5'), ('athb_heating_setpoint', '-0.5 to 0')]),
     r'the ranges of athb_heating_setpoint \(-0\.5 to 0\) and of athb_cooling_setpoint \(0 to 0\.5\) overlap, '
     r'and the heating setpoint must be lower than the cooling one in each simulation: give ranges that do not '
     r'overlap\.$'),
    (dict(parameters_type='pmv hook setpoints', sampling='lhs',
          parameters=[('pmv_hook_heating_setpoint', '-0.7 to 0.2'), ('pmv_hook_cooling_setpoint', '0.1 to 0.7')]),
     r'the ranges of pmv_hook_heating_setpoint \(-0\.7 to 0\.2\) and of pmv_hook_cooling_setpoint'),
    (dict(parameters_type='sun2026 setpoints', parameters=[('set_offset', '1 to 3')]), 'the full set needs options'),
    (dict(parameters_type='sun2026 setpoints', parameters=[('set_offset', '1, 2')], comfort_mode='3'),
     'comfort_mode: choose one of'),
    (dict(parameters_type='athb setpoints', parameters=[('athb_met', '1.1, 1.3')], met='high'),
     "met: 'high' is not a number"),
    (dict(parameters_type='athb setpoints', parameters=[('clothing_insulation', '0.5, 0.7')]),
     "'clothing_insulation' is not a parameter of the athb setpoints"),
    (dict(parameters_type='pmv hook setpoints', parameters=[('pmv_hook_clo', '0.5')], clo='adaptive'),
     "clo: 'adaptive' is not a number"),
    (dict(parameters_type='pmv hook setpoints', parameters=[('pmv_hook_clo', '0.5')], temperature_range='30 10'),
     'temperature_range: enter the lowest and the highest temperature'),
    (dict(parameters_type='pmv hook setpoints', parameters=[('pmv_hook_clo', '0.5')], max_iterations='0'),
     'max_iterations: enter a whole number greater than 0'),
    (dict(parameters_type='pmv hook setpoints', parameters=[('set_clo', '0.5')]),
     "'set_clo' is not a parameter of the pmv hook setpoints"),
])
def test_wrong_arguments_of_the_parametric_study_of_the_setpoints_of_the_hooks(tmp_path, values, message):
    with pytest.raises(FormError, match=message):
        forms.parametric_arguments(_parametric_form(tmp_path, **values))


# Tasks ---------------------------------------------------------------------------------------------------------------

def test_the_occupied_zones_of_an_idf(monkeypatch):
    from accim.gui import tasks
    from accim.sim import accis, targets

    monkeypatch.setattr(accis, 'load_idf', lambda idf, version: 'BUILDING')
    monkeypatch.setattr(targets, 'resolve_targets',
                        lambda building: [SimpleNamespace(zone_name=zone) for zone in ('Z1', 'Z2', 'Z1')])

    assert tasks.occupied_zones('model.idf') == ['Z1', 'Z2']


class _Building:
    saved = None

    def saveas(self, path):
        self.saved = path


def test_the_task_of_the_apmv_setpoints(tmp_path, monkeypatch):
    from accim.gui import tasks
    from accim.sim import accis, apmv

    calls, building = [], _Building()
    monkeypatch.setattr(accis, 'load_idf', lambda idf, version: calls.append(('load', idf, version)) or building)
    for name in ('set_zones_always_occupied', 'add_vrf_system', 'apply_apmv_setpoints', 'set_pmv_input_parameters'):
        monkeypatch.setattr(apmv, name, lambda b, _name=name, **kwargs: calls.append((_name, kwargs)))
    (tmp_path / 'model.idf').write_text('')
    arguments = forms.apmv_arguments(_apmv_form(tmp_path, always_occupied=True, air_velocity='0.2'))

    assert tasks.apply_apmv(arguments) == 'model_aPMV.idf' and building.saved == 'model_aPMV.idf'
    # The inputs of the PMV are set before the setpoints (the metabolic correction of the ePMV reads them)
    assert [call[0] for call in calls] == ['load', 'set_zones_always_occupied', 'add_vrf_system',
                                           'set_pmv_input_parameters', 'apply_apmv_setpoints']
    assert calls[2][1] == {'supply_air_temp_input_method': 'temperature difference'}
    assert calls[3][1] == {'air_velocity': 0.2} and calls[4][1] == arguments['apmv']


@needs_energyplus
def test_the_apmv_setpoints_of_the_form_on_the_sample_model(tmp_path, monkeypatch):
    from accim.gui import tasks

    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    monkeypatch.chdir(tmp_path)

    assert tasks.apply_apmv(forms.apmv_arguments(_apmv_form(tmp_path))) == 'model_aPMV.idf'
    text = (tmp_path / 'model_aPMV.idf').read_text(encoding='latin-1')
    assert 'apply_aPMV_' in text and 'set_zone_input_data_' in text
    assert 'count_ppd_weighted_hours_' not in text
    # Method C of CEN/TR 16798-2, with its box (task H3 of the review of accim 1.2.0)
    assert forms.APMV_DEFAULTS['report_ppd_weighted_hours'] is False
    assert 'report_ppd_weighted_hours' not in forms.apmv_arguments(_apmv_form(tmp_path))['apmv']
    arguments = forms.apmv_arguments(_apmv_form(tmp_path, index='pmv', report_ppd_weighted_hours=True))
    assert arguments['apmv']['report_ppd_weighted_hours'] is True
    assert tasks.apply_apmv(arguments) == 'model_PMV.idf'
    text = (tmp_path / 'model_PMV.idf').read_text(encoding='latin-1')
    assert 'count_ppd_weighted_hours_Block1_Zone1' in text and 'PPD Weighted Hours_Block1_Zone2' in text


def test_the_task_of_the_epmv_setpoints(tmp_path, monkeypatch):
    from accim.gui import tasks
    from accim.sim import accis, apmv

    calls, building = [], _Building()
    monkeypatch.setattr(accis, 'load_idf', lambda idf, version: building)
    for name in ('add_vrf_system', 'apply_apmv_setpoints', 'apply_epmv_setpoints', 'apply_pmv_setpoints'):
        monkeypatch.setattr(apmv, name, lambda b, _name=name, **kwargs: calls.append((_name, kwargs)))
    (tmp_path / 'model.idf').write_text('')

    for index, function in (('epmv', 'apply_epmv_setpoints'), ('pmv', 'apply_pmv_setpoints')):
        arguments = forms.apmv_arguments(_apmv_form(tmp_path, index=index))
        assert tasks.apply_apmv(arguments) == arguments['output_idf'] == building.saved
        assert calls[-1] == (function, arguments['apmv'])


def test_the_task_gives_the_mixed_mode_to_the_function_of_the_index(tmp_path, monkeypatch):
    from accim.gui import tasks
    from accim.sim import accis, apmv

    calls, building = [], _Building()
    monkeypatch.setattr(accis, 'load_idf', lambda idf, version: building)
    for name in ('add_vrf_system', *forms.PMV_INDEX_FUNCTIONS.values()):
        monkeypatch.setattr(apmv, name, lambda b, _name=name, **kwargs: calls.append((_name, kwargs)))
    (tmp_path / 'model.idf').write_text('')

    for index, function in forms.PMV_INDEX_FUNCTIONS.items():
        # Without its box, the call is that of before: none of its arguments, whatever its fields say
        arguments = forms.apmv_arguments(_apmv_form(tmp_path, index=index, min_outdoor_temp='12'))
        assert tasks.apply_apmv(arguments) == arguments['output_idf'] == building.saved
        assert calls[-1][0] == function and _mixed_mode(calls[-1][1]) == {}
        # With it, the function of the index gets the arguments of the windows, the rule among them
        arguments = forms.apmv_arguments(_apmv_form(tmp_path, index=index, mixed_mode=True, min_outdoor_temp='12',
                                                    mixed_mode_control='rule'))
        assert tasks.apply_apmv(arguments) == arguments['output_idf'] == building.saved
        assert calls[-1] == (function, arguments['apmv'])
        assert _mixed_mode(calls[-1][1]) == dict(_PMV_WINDOWS, min_outdoor_temp=12, mixed_mode_control='rule')
    # The VRF systems are added before, as without mixed mode
    assert [call[0] for call in calls[-2:]] == ['add_vrf_system', 'apply_pmv_setpoints']


@needs_energyplus
def test_the_epmv_setpoints_with_the_metabolic_correction_on_the_sample_model(tmp_path, monkeypatch):
    from accim.gui import tasks

    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    monkeypatch.chdir(tmp_path)

    # The activity level of the form is that which the metabolic correction reduces
    assert tasks.apply_apmv(forms.apmv_arguments(_apmv_form(tmp_path, index='epmv', metabolic_correction=True,
                                                            activity_level='110'))) == 'model_ePMV.idf'
    text = (tmp_path / 'model_ePMV.idf').read_text(encoding='latin-1')
    assert 'apply_ePMV_' in text and 'correct_activity_People_Block1_Zone1' in text
    assert re.search(r'Activity_base_People_Block1_Zone1,\s*!- Name\s*Sch_Act_People_Block1_Zone1,', text)


def test_the_zones_of_the_apmv_setpoints_get_their_keys_in_the_model(monkeypatch):
    from accim.gui import tasks
    from accim.sim import targets

    monkeypatch.setattr(targets, 'resolve_targets', lambda building: [
        SimpleNamespace(zone_name='Zone1', df_key='Zone1'), SimpleNamespace(zone_name='Zone2', df_key='Space2 People2')])

    # By the name of the zone or its key, in any case
    assert tasks.apmv_target_keys('BUILDING', {'pmv_cooling_setpoint': {'zone1': 0.7, 'ZONE2': 0.6},
                                               'adaptive_coefficient_cooling': {'space2 people2': 0.3}}) == {
        'pmv_cooling_setpoint': {'Zone1': 0.7, 'Space2 People2': 0.6},
        'adaptive_coefficient_cooling': {'Space2 People2': 0.3}}
    with pytest.raises(ValueError, match='Zone3 is not an occupied zone of model.idf: they are Zone1, Zone2'):
        tasks.apmv_target_keys('BUILDING', {'pmv_cooling_setpoint': {'Zone3': 0.7}}, 'model.idf')


@needs_energyplus
def test_the_apmv_setpoints_of_each_zone_on_the_sample_model(tmp_path, monkeypatch):
    import re

    from accim.gui import tasks

    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    monkeypatch.chdir(tmp_path)

    tasks.apply_apmv(forms.apmv_arguments(_apmv_form(tmp_path, zone_setpoints=[('block1:zone1',
                                                                                'pmv_cooling_setpoint=0.7')])))

    text = (tmp_path / 'model_aPMV.idf').read_text(encoding='latin-1')
    assert sorted(re.findall(r'set pmv_cooling_sp_(\w+) = ([-\d.]+)', text)) == [('Block1_Zone1', '0.7'),
                                                                                  ('Block1_Zone2', '0.5')]


@needs_energyplus
def test_the_mixed_mode_of_the_pmv_setpoints_of_the_form_on_the_sample_model(tmp_path, monkeypatch):
    from accim.gui import tasks
    from accim.sim import accis
    from accim.sim import pmv_mixed_mode as mm

    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    monkeypatch.chdir(tmp_path)
    # The models that the task reads, changes and writes
    load_idf, models = accis.load_idf, []
    monkeypatch.setattr(accis, 'load_idf', lambda idf, version: models.append(load_idf(idf, version)) or models[-1])

    def written(name, **values):
        """The model that the task writes with a form, its text, and the arguments of mixed mode of the form."""
        arguments = forms.apmv_arguments(_apmv_form(tmp_path, **values))
        assert tasks.apply_apmv(arguments) == name
        return models[-1], (tmp_path / name).read_text(encoding='latin-1'), _mixed_mode(arguments['apmv'])

    # Without its box, the model is that of before: the EMS does not open its windows
    building, text, given = written('model_aPMV.idf')
    assert given == {} and not mm.has_mixed_mode(building)
    assert 'apply_aPMV_Block1_Zone1' in text and mm.PROGRAM_PREFIX not in text
    # With it (and the ePMV), the program of the mixed mode of each zone, whose inputs are the values of the fields
    building, text, given = written('model_ePMV.idf', index='epmv', mixed_mode=True, ventilation_control='2',
                                    ventilation_setpoint_offset='-0.1', max_wind_speed='6')
    assert given == dict(_PMV_WINDOWS_BY_TEMPERATURES, ventilation_setpoint_offset=-0.1, max_wind_speed=6)
    assert mm.mixed_mode_zones(building) == {'Block1_Zone1': given, 'Block1_Zone2': given}
    assert 'apply_ePMV_Block1_Zone1' in text and mm.INIT_PROGRAM not in text
    assert f'{mm.PROGRAM_PREFIX}Block1_Zone1' in text and f'{mm.PROGRAM_PREFIX}Block1_Zone2' in text
    # ... and (with the PMV) the rule, whose input is its code
    building, text, given = written('model_PMV.idf', index='pmv', mixed_mode=True, mixed_mode_control='rule',
                                    ventilation_control='2')
    assert given == dict(_PMV_WINDOWS_BY_TEMPERATURES, mixed_mode_control='rule')
    own = dict(given, mixed_mode_control=1)
    assert mm.mixed_mode_zones(building) == {'Block1_Zone1': own, 'Block1_Zone2': own}
    assert 'apply_PMV_Block1_Zone1' in text and f'{mm.PROGRAM_PREFIX}Block1_Zone1' in text and mm.INIT_PROGRAM in text
    assert 'AutoOpening_' not in text
    # ... and the automatic opening of the windows, the default (the model has the inputs of the opening factor too)
    building, text, given = written('model_aPMV.idf', mixed_mode=True)
    assert given == _PMV_WINDOWS
    own = dict(given, **_PMV_OPENING_FACTOR)
    assert mm.mixed_mode_zones(building) == {'Block1_Zone1': own, 'Block1_Zone2': own}
    assert 'AutoOpening_Block1_Zone1' in text and 'AutoOpening_Block1_Zone2' in text


def test_the_task_of_rename_epw_files(tmp_path, monkeypatch):
    import accim.data.preprocessing as preprocessing
    from accim.gui import tasks

    received = {}

    def rename_epw_files(**kwargs):
        received.update(kwargs)
        (tmp_path / 'Spain_Sevilla_Present.epw').write_text('')

    monkeypatch.setattr(preprocessing, 'rename_epw_files', rename_epw_files)
    monkeypatch.chdir(tmp_path)

    assert tasks.rename_epws({'epw_files': ['a.epw']}) == ['Spain_Sevilla_Present.epw']
    assert received == {'epw_files': ['a.epw']}


def test_the_task_of_the_setpoints_of_the_hooks(tmp_path, monkeypatch, capsys):
    from accim.gui import tasks
    from accim.sim import accis, comfort_hooks

    calls, building = [], _Building()
    monkeypatch.setattr(accis, 'load_idf', lambda idf, version: calls.append(('load', idf, version)) or building)
    for name in (*forms.HOOK_SETPOINT_FUNCTIONS.values(), 'add_people_input_outputs'):
        monkeypatch.setattr(comfort_hooks, name,
                            lambda b, *args, _name=name, **kwargs: calls.append((_name, args, kwargs)))
    (tmp_path / 'model[x.idf').write_text('')

    for setpoints, function in forms.HOOK_SETPOINT_FUNCTIONS.items():
        calls.clear()
        values = dict(cooling_setpoint='28', heating_setpoint='20') if setpoints == 'set' else {}
        arguments = forms.hook_setpoints_arguments(_hook_form(tmp_path, setpoints=setpoints, **values))
        assert tasks.apply_hook_setpoints(arguments) == arguments['output_idf'] == building.saved
        assert calls == [('load', 'model[x.idf', 'auto'), (function, (), arguments['hook'])]
    assert "Simulate it with the backend 'api'" in capsys.readouterr().out
    # The outputs of the inputs of the occupants too, at the frequencies of those of the hook
    calls.clear()
    tasks.apply_hook_setpoints(forms.hook_setpoints_arguments(_hook_form(
        tmp_path, occupant_outputs=True, output_frequencies=['timestep'])))
    assert calls[1:] == [('apply_athb_setpoints', (), {'output_frequencies': ['timestep']}),
                         ('add_people_input_outputs', (['timestep'],), {})]


@needs_energyplus
def test_the_setpoints_of_the_hooks_of_the_form_on_the_sample_model(tmp_path, monkeypatch):
    from accim.gui import tasks
    from accim.sim.ems.hook_arguments import hook_arguments_of_file
    from accim.sim.ems.hook_setpoints import hook_zones_of_file

    from .test_comfort_hooks import _model

    # An output IDF of the ACCIS (full air-conditioning, hourly outputs)
    _model(tmp_path).saveas(str(tmp_path / 'model[x.idf'))
    before = (tmp_path / 'model[x.idf').read_bytes()
    monkeypatch.chdir(tmp_path)

    arguments = forms.hook_setpoints_arguments(_hook_form(
        tmp_path, cooling_setpoint='0.4', met='1.2', output_frequencies=['timestep'], occupant_outputs=True))
    assert tasks.apply_hook_setpoints(arguments) == 'model[x_ATHB.idf'
    # The model keeps the arguments of its hook, with which run_ep makes it again
    kept = hook_arguments_of_file(tmp_path / 'model[x_ATHB.idf')
    assert (kept['kind'], kept['athb_cooling_setpoint'], kept['athb_heating_setpoint'], kept['met']) == (
        3, 0.4, -0.5, 1.2)
    assert sorted(hook_zones_of_file(tmp_path / 'model[x_ATHB.idf')) == ['Block1_Zone1', 'Block1_Zone2']
    text = (tmp_path / 'model[x_ATHB.idf').read_text(encoding='latin-1')
    assert 'ATHB_PMV_Block1_Zone1' in text and 'Schedule Value' in text
    # With the output of the relative humidity that the hook reads, for check 4 of verify_accim_simulation
    assert 'HookRH_Block1_Zone1' in text
    # The setpoints of the SET with the fallback of the EMS, whose hook reads the occupants from the People objects
    arguments = forms.hook_setpoints_arguments(_hook_form(
        tmp_path, setpoints='set', cooling_setpoint='27', heating_setpoint='21', method='bisection', tr_mode='zone',
        ems_fallback=True, ems_slope='0.8'))
    assert tasks.apply_hook_setpoints(arguments) == 'model[x_SET.idf'
    kept = hook_arguments_of_file(tmp_path / 'model[x_SET.idf')
    assert (kept['kind'], kept['ems_fallback'], kept['ems_relaxation'], kept['ems_slope']) == (1, 1, 0.5, 0.8)
    assert 'SetSETFeedback_Block1_Zone1' in (tmp_path / 'model[x_SET.idf').read_text(encoding='latin-1')
    # The function refuses the fallback with the hook of the table (the defaults of the form), and writes no model
    arguments = forms.hook_setpoints_arguments(_hook_form(
        tmp_path, setpoints='set', cooling_setpoint='27', heating_setpoint='21', met='1.1', clo='0.5', air_speed='0.1',
        ems_fallback=True, output_idf='refused.idf'))
    with pytest.raises(ValueError, match='it needs the hook that reads them'):
        tasks.apply_hook_setpoints(arguments)
    assert not (tmp_path / 'refused.idf').exists()
    # Comfort standard 24 with the fallback of the EMS, and the PMV of the hook
    arguments = forms.hook_setpoints_arguments(_hook_form(tmp_path, setpoints='sun2026', ems_fallback=True))
    assert tasks.apply_hook_setpoints(arguments) == 'model[x_Sun2026.idf'
    kept = hook_arguments_of_file(tmp_path / 'model[x_Sun2026.idf')
    assert kept['kind'] == 2 and kept['ems_fallback'] == 1
    assert 'SetSETFeedback_Block1_Zone1' in (tmp_path / 'model[x_Sun2026.idf').read_text(encoding='latin-1')
    arguments = forms.hook_setpoints_arguments(_hook_form(tmp_path, setpoints='pmv', cooling_setpoint='0.7'))
    assert tasks.apply_hook_setpoints(arguments) == 'model[x_PMVhook.idf'
    kept = hook_arguments_of_file(tmp_path / 'model[x_PMVhook.idf')
    assert kept['kind'] == 4 and kept['pmv_cooling_setpoint'] == 0.7
    # The IDF with the ACCIS is not changed, and keeps no hook
    assert (tmp_path / 'model[x.idf').read_bytes() == before
    assert hook_arguments_of_file(tmp_path / 'model[x.idf') is None
    # The tab of the simulations runs them all with the backend of the API and nothing else: run_ep, with the
    # arguments of its form, gives each model the hook that it keeps (in the process of its simulation)
    import accim.sim.energyplus_api as energyplus_api
    from accim.run import run_ep

    calls = []
    monkeypatch.setattr(energyplus_api, 'run_simulations',
                        lambda jobs, processes=2, **kwargs: calls.append(([job[0] for job in jobs], kwargs)) or [])
    (tmp_path / 'Seville.epw').write_text('', encoding='utf-8')
    run_ep(**forms.run_ep_arguments(dict(forms.RUN_DEFAULTS, folder=str(tmp_path), backend='api')))
    assert calls == [(['model[x.idf', 'model[x_ATHB.idf', 'model[x_PMVhook.idf', 'model[x_SET.idf',
                       'model[x_Sun2026.idf'], {'kept_hook': True})]


def test_the_tasks_of_table(tmp_path, monkeypatch):
    import accim.data.postprocessing.main as postprocessing
    from accim.gui import tasks

    made = {}

    class FakeTable:
        def __init__(self, **kwargs):
            made['table'] = kwargs
            self.formatted = []

        def format_table(self, type_of_table):
            self.formatted.append(type_of_table)

        def scatter_plot(self, **kwargs):
            made['scatter'] = kwargs
            Path(kwargs['figname'] + '.png').write_text('')

        def time_plot(self, **kwargs):
            made['time'] = kwargs

    monkeypatch.setattr(postprocessing, 'Table', FakeTable)
    monkeypatch.chdir(tmp_path)

    table = tasks.make_table({'table': {'datasets': ['a.csv']}, 'type_of_table': 'energy demand'})
    assert made['table'] == {'datasets': ['a.csv']} and table.formatted == ['energy demand']
    path = tasks.make_figure(table, {'figure_type': 'scatter', 'kwargs': {'figname': 'figure', 'dpi': 150}})
    assert path == str(tmp_path / 'figure.png') and made['scatter'] == {'figname': 'figure', 'dpi': 150}
    tasks.make_figure(table, {'figure_type': 'time', 'kwargs': {'figname': 'other'}})
    assert made['time'] == {'figname': 'other'}
    import matplotlib

    assert matplotlib.get_backend().lower() == 'agg'


def test_the_task_of_the_parametric_study(tmp_path, monkeypatch):
    # The parametric module (it needs besos)
    pytest.importorskip('besos')
    import accim.parametric_and_optimisation.main as main_module
    from accim.gui import tasks
    from accim.sim import accis

    calls = []

    class FakeSimulation:
        def __init__(self, **kwargs):
            calls.append(('init', kwargs))
            self.parameters_values_df = pd.DataFrame({'x': [1, 2]})

        def __getattr__(self, name):
            def method(**kwargs):
                calls.append((name, kwargs))
                return {'meters': 'METERS'} if name == 'select_outputs' else 'RESULTS'
            return method

    monkeypatch.setattr(main_module, 'ParametricSimulation', FakeSimulation)
    monkeypatch.setattr(accis, 'load_idf', lambda idf, version: 'BUILDING')

    arguments = forms.parametric_arguments(_parametric_form(tmp_path, epws=['a.epw']))
    assert tasks.parametric_study(arguments) == 'RESULTS'
    assert [call[0] for call in calls] == ['init', 'discover_available_outputs', 'select_outputs',
                                           'apply_outputs_preflight', 'set_output_readers', 'set_parameters',
                                           'set_problem', 'sampling_full_set', 'run_parametric_simulation']
    assert calls[0][1] == dict(buildings=['BUILDING'], epws=['a.epw'], parameters_type='accim predefined model',
                               output_frequencies=['hourly'], script_type='vrf_mm')
    assert calls[2][1]['meters'] == ['Heating:Electricity', 'Cooling:Electricity']
    assert calls[4][1] == {'df_output_meter': 'METERS'}
    assert calls[5][1] == dict(accis_params_dict={'comfort_standard': [1, 2], 'category': [1, 2, 3]},
                               use_default_values=True)
    assert calls[-1][1]['out_dir'] == 'gui_parametric_results' and calls[-1][1]['processes'] == 2
    lhs = forms.parametric_arguments(_parametric_form(
        tmp_path, epws=['a.epw'], parameters_type='accim custom model', sampling='lhs', samples='3',
        parameters=[('custom_slope', '0.2 to 0.6')]))
    calls.clear()
    tasks.parametric_study(lhs)
    assert ('sampling_lhs', {'num_samples': 3}) in calls
    # The existing HVAC systems get their arguments
    existing = forms.parametric_arguments(_parametric_form(
        tmp_path, epws=['a.epw'], script_type='ex_ac', existing_hvac_widen_outdoor_temperature_limits=True))
    calls.clear()
    tasks.parametric_study(existing)
    assert calls[0][1] == dict(buildings=['BUILDING'], epws=['a.epw'], parameters_type='accim predefined model',
                               output_frequencies=['hourly'], script_type='ex_ac', **existing['existing_hvac'])
    assert calls[0][1]['existing_hvac_widen_outdoor_temperature_limits'] is True


def test_the_task_of_the_parametric_study_of_the_setpoints_of_the_hooks(tmp_path, monkeypatch):
    # The parametric module (it needs besos)
    pytest.importorskip('besos')
    import accim.parametric_and_optimisation.main as main_module
    from accim.gui import tasks
    from accim.parametric_and_optimisation import set_setpoints
    from accim.sim import accis

    calls = []

    class FakeSimulation:
        def __init__(self, **kwargs):
            calls.append(('init', kwargs))
            self.buildings = ['MODEL WITH THE SETPOINTS']
            self.parameters_values_df = pd.DataFrame({'x': [1, 2]})

        def __getattr__(self, name):
            def method(**kwargs):
                calls.append((name, kwargs))
                return {'meters': 'METERS'} if name == 'select_outputs' else 'RESULTS'
            return method

    # The simulations take the arguments of the setpoints of a hook
    assert 'setpoints_arguments' in inspect.signature(main_module.ParametricSimulation).parameters
    monkeypatch.setattr(main_module, 'ParametricSimulation', FakeSimulation)
    monkeypatch.setattr(accis, 'load_idf', lambda idf, version: 'BUILDING')
    monkeypatch.setattr(set_setpoints, 'check_parameters',
                        lambda buildings, parameters: calls.append(('check_parameters', (buildings, parameters))))

    arguments = forms.parametric_arguments(_parametric_form(
        tmp_path, epws=['a.epw'], parameters_type='sun2026 setpoints', script_type='vrf_ac', sampling='lhs',
        samples='4', parameters=[('set_offset', '1 to 5')], comfort_mode='2', set_offset='2', ems_fallback=True))
    assert tasks.parametric_study(arguments) == 'RESULTS'
    # The steps of the other parameters types, with the arguments of the hook in the simulation; and the check of
    # the parameters of the parametric module with the models that have the setpoints, before the test simulation
    # that finds the outputs
    assert [call[0] for call in calls] == ['init', 'check_parameters', 'discover_available_outputs', 'select_outputs',
                                           'apply_outputs_preflight', 'set_output_readers', 'set_parameters',
                                           'set_problem', 'sampling_lhs', 'run_parametric_simulation']
    assert calls[0][1] == dict(buildings=['BUILDING'], epws=['a.epw'], parameters_type='sun2026 setpoints',
                               output_frequencies=['hourly'], script_type='vrf_ac',
                               setpoints_arguments={'comfort_mode': 2, 'set_offset': 2, 'ems_fallback': True})
    assert calls[0][1]['setpoints_arguments'] is not arguments['setpoints_arguments']
    assert calls[1][1] == (['MODEL WITH THE SETPOINTS'], {'set_offset': (1, 5)})
    assert calls[6][1] == dict(accis_params_dict={'set_offset': (1, 5)}, use_default_values=True)
    # The models of accim are not checked there: the steps of before
    calls.clear()
    tasks.parametric_study(forms.parametric_arguments(_parametric_form(tmp_path, epws=['a.epw'])))
    assert [call[0] for call in calls][:2] == ['init', 'discover_available_outputs']
    assert 'setpoints_arguments' not in calls[0][1]
    # No arguments of the form: an empty dictionary, the defaults of the function
    arguments = forms.parametric_arguments(_parametric_form(
        tmp_path, epws=['a.epw'], parameters_type='athb setpoints', parameters=[('athb_cooling_setpoint', '0.3, 0.5')]))
    calls.clear()
    tasks.parametric_study(arguments)
    assert calls[0][1]['setpoints_arguments'] == {} and calls[0][1]['parameters_type'] == 'athb setpoints'
    assert ('sampling_full_set', {}) in calls


def _study_form(folder, **values):
    """The form of a parametric study of the sample model in a new folder, with a run period of a day of July and the
    EPW of the repository; the test is skipped without the parametric module (it needs besos), EnergyPlus 25.1 or
    that EPW."""
    pytest.importorskip('besos')
    from accim.energyplus import find_energyplus
    from accim.sim.accis import load_idf

    epw = REPO / 'Seville_Present.epw'
    if find_energyplus('25.1', required=False) is None or not epw.exists():
        pytest.skip('needs EnergyPlus 25.1 and the EPW of the repository')
    folder.mkdir()
    shutil.copy(SAMPLE_IDF, folder / 'model.idf')
    shutil.copy(epw, folder / epw.name)
    model = load_idf(folder / 'model.idf')
    run_period = model.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 7, 15
    run_period.End_Month, run_period.End_Day_of_Month = 7, 15
    model.save()
    return dict(dict(forms.PARAMETRIC_DEFAULTS, folder=str(folder), idf='model.idf', epws=[epw.name],
                     script_type='vrf_ac', meters='Cooling:Electricity, Heating:Electricity', processes='2'),
                **values)


def _study(form, monkeypatch):
    """Run the parametric study of a form, as the tab does.

    :return: Its results, and the arguments of the hook that the model of the study keeps (that of the copy of the
        folder of the results, before the parameters of each simulation).
    """
    from accim.gui import tasks
    from accim.sim.ems.hook_arguments import hook_arguments_of_file

    monkeypatch.chdir(form['folder'])
    arguments = forms.parametric_arguments(form)
    results = tasks.parametric_study(arguments)
    models = list((Path(form['folder']) / arguments['out_dir']).glob('accim_idf_backup_model_pre_parametric_*.idf'))
    assert len(models) == 1 and len(results) == forms.parametric_simulation_count(arguments)
    return results, hook_arguments_of_file(models[0])


@needs_energyplus
def test_the_parametric_study_of_comfort_standard_24_of_the_form_on_the_sample_model(tmp_path, monkeypatch):
    # The half-width of the band of TSV as the parameter, with the fallback of the EMS (EnergyPlus alone runs it)
    results, kept = _study(_study_form(tmp_path / 'parameter', parameters_type='sun2026 setpoints', ems_fallback=True,
                                       tsv_limit='0.7', parameters=[('tsv_limit', '0.5, 1.0')]), monkeypatch)
    assert list(results['tsv_limit']) == [0.5, 1.0] and list(results['epw']) == ['Seville_Present'] * 2
    cooling = list(results['Cooling:Electricity'])
    # The wider band needs less cooling; no heating in a day of July in Seville
    assert cooling[0] > cooling[1] > 0 and list(results['Heating:Electricity']) == [0, 0]
    # The model of the study has the setpoints of the hook with the arguments of the form
    assert (kept['kind'], kept['comfort_mode'], kept['tsv_limit'], kept['ems_fallback']) == (2, 1, 0.7, 1)
    # That half-width as an argument of the form gives the result of that of the parameter, digit by digit (the
    # parameter of this study leaves the relaxation of the fallback as it is)
    other, kept = _study(_study_form(tmp_path / 'argument', parameters_type='sun2026 setpoints', ems_fallback=True,
                                     tsv_limit='1.0', parameters=[('ems_relaxation', '0.5')]), monkeypatch)
    assert (kept['tsv_limit'], kept['ems_relaxation']) == (1.0, 0.5)
    assert list(other['Cooling:Electricity']) == [cooling[1]] and list(other['ems_relaxation']) == [0.5]


@needs_energyplus
def test_the_parametric_study_of_the_setpoints_of_the_set_of_the_form_on_the_sample_model(tmp_path, monkeypatch):
    # The hook of the SET needs pythermalcomfort (with numba) and the Python API of EnergyPlus, with which each
    # simulation of the study runs in its own process
    import importlib

    from accim.energyplus import find_energyplus

    try:
        importlib.import_module('pythermalcomfort.models')
    except ImportError as error:
        pytest.skip(f'needs pythermalcomfort.models: {error}')
    folder = find_energyplus('25.1', required=False)
    if folder is None or not (folder / 'pyenergyplus').is_dir():
        pytest.skip('needs EnergyPlus 25.1 with its Python API')
    form = _study_form(tmp_path / 'set', parameters_type='set setpoints', cooling_setpoint='27', heating_setpoint='21',
                       met='1.1', clo='0.5', air_speed='0.1', parameters=[('set_cooling_setpoint', '26, 28')])
    results, kept = _study(form, monkeypatch)
    assert list(results['set_cooling_setpoint']) == [26, 28]
    cooling = list(results['Cooling:Electricity'])
    # The higher cooling setpoint of the SET needs less cooling
    assert cooling[0] > cooling[1] > 0 and list(results['Heating:Electricity']) == [0, 0]
    # The model of the study has the setpoints of the form, which the parameter changes in each simulation
    assert (kept['kind'], kept['set_cooling_setpoint'], kept['set_heating_setpoint'], kept['met'], kept['clo'],
            kept['air_speed']) == (1, 27, 21, 1.1, 0.5, 0.1)
    assert 'ems_fallback' not in kept
    # A value of the parameter that crosses the heating setpoint of the form is found before any simulation
    form['parameters'] = [('set_cooling_setpoint', '20, 28')]
    form['out_dir'] = 'crossed'
    with pytest.raises(ValueError, match='The parameter set_cooling_setpoint cannot take the value 20'):
        _study(form, monkeypatch)
    assert not (tmp_path / 'set' / 'crossed').exists()


@needs_energyplus
def test_the_parametric_study_of_the_form_on_a_model_whose_outputs_have_a_schedule(tmp_path, monkeypatch):
    # A model with outputs with a schedule of their own, hourly and daily ones with the schedule 'On' of the model, as
    # a model generated by DesignBuilder has (that of the PTAC units of the tests of the golden master). besos does not
    # read the lines of the daily ones in the ESO file: the study finds the outputs of the model with a test simulation
    # without those schedules (until 2026-12-12 it stopped there, with AttributeError: 'NoneType' object has no
    # attribute 'keys'), and the model keeps them
    from accim.sim.accis import load_idf

    outputs = (('Zone Mean Air Temperature', 'hourly'), ('Zone Mean Air Temperature', 'daily'),
               ('Zone Air Relative Humidity', 'daily'))

    def form(name, schedule):
        values = _study_form(tmp_path / name, parameters_type='sun2026 setpoints', ems_fallback=True,
                             tsv_limit='0.7', parameters=[('tsv_limit', '0.5, 1.0')])
        model = load_idf(tmp_path / name / 'model.idf')
        for variable, frequency in outputs:
            model.newidfobject('Output:Variable', Key_Value='*', Variable_Name=variable,
                               Reporting_Frequency=frequency, Schedule_Name=schedule)
        model.save()
        return values

    results, _ = _study(form('scheduled', 'On'), monkeypatch)
    cooling = list(results['Cooling:Electricity'])
    assert list(results['tsv_limit']) == [0.5, 1.0] and cooling[0] > cooling[1] > 0
    kept = load_idf(tmp_path / 'scheduled' / 'model.idf').idfobjects['Output:Variable']
    assert [(output.Variable_Name, output.Reporting_Frequency, output.Schedule_Name) for output in kept] == [
        (variable, frequency, 'On') for variable, frequency in outputs]
    # The results of the model with those outputs without a schedule, digit by digit
    other, _ = _study(form('plain', ''), monkeypatch)
    assert list(other['Cooling:Electricity']) == cooling
    assert list(other['Heating:Electricity']) == list(results['Heating:Electricity']) == [0, 0]


def test_the_parametric_simulation_accepts_the_arguments_of_the_existing_hvac_systems():
    # The parametric module (it needs besos)
    pytest.importorskip('besos')
    from accim.parametric_and_optimisation.main import ParametricSimulation

    parameters = inspect.signature(ParametricSimulation).parameters
    assert all(parameters[name].default == (None if default == '' else default)
               for name, default in forms.EXISTING_HVAC_DEFAULTS.items())


def test_the_tasks_of_the_sessions(tmp_path, monkeypatch):
    from accim.gui import tasks
    from accim.utils import save_session

    monkeypatch.chdir(tmp_path)
    objects = {tasks.SESSION_FORMS: {'folder': str(tmp_path), 'run': {'processes': '3'}},
               'parametric_results': pd.DataFrame({'custom_slope': [0.3], 'Heating:Electricity': [1.0]})}

    paths = tasks.save_session(str(tmp_path / 'gui_session.pkl'), objects)

    assert paths == (str(tmp_path / 'gui_session.pkl'), str(tmp_path / 'gui_session.json'))
    session = tasks.open_session(paths[0])
    assert session[tasks.SESSION_FORMS] == objects[tasks.SESSION_FORMS]
    pd.testing.assert_frame_equal(session['parametric_results'], objects['parametric_results'])
    # The sessions saved in Python are not those of the interface
    save_session('python_session', csvs=['a.csv'])
    with pytest.raises(ValueError, match='is a session saved in Python, with csvs, not by the interface'):
        tasks.open_session(str(tmp_path / 'python_session.pkl'))


def test_the_tasks_that_save_and_open_tables(monkeypatch):
    import accim.data.postprocessing.main as postprocessing
    from accim.gui import tasks

    calls = []

    class FakeTable:
        type_of_table, custom_cols = 'custom', ['Cooling']

        def save(self, path):
            calls.append(('save', path))
            return 'table.pkl', 'table.json'

        def format_table(self, **kwargs):
            calls.append(('format_table', kwargs))

        @classmethod
        def load(cls, path):
            calls.append(('load', path))
            return cls()

    monkeypatch.setattr(postprocessing, 'Table', FakeTable)

    assert tasks.save_table(FakeTable(), 'table.pkl') == ('table.pkl', 'table.json')
    # The table that is opened gets the columns that it had (its rows may have been filtered by a figure)
    assert isinstance(tasks.open_table('table.pkl'), FakeTable)
    assert calls == [('save', 'table.pkl'), ('load', 'table.pkl'),
                     ('format_table', {'type_of_table': 'custom', 'custom_cols': ['Cooling']})]
    assert tasks.table_format(SimpleNamespace()) == {'type_of_table': 'all'}
    assert tasks.table_format(SimpleNamespace(type_of_table='energy demand', custom_cols=[])) == {
        'type_of_table': 'energy demand'}


@needs_energyplus
@pytest.mark.parametrize('script_type', ['vrf_ac', 'vrf_mm', 'ex_mm'])
def test_add_accis_runs_with_the_arguments_of_the_form(tmp_path, monkeypatch, script_type):
    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    arguments = forms.add_accis_arguments(_form(tmp_path, script_type=script_type, category='2 3',
                                                output_type='simplified'))

    def prompt(text=''):
        raise AssertionError(f'AddAccis asked {text!r}')

    monkeypatch.setattr(builtins, 'input', prompt)
    monkeypatch.chdir(tmp_path)
    from accim.sim.accis import AddAccis

    written = AddAccis(**arguments).output_idfs
    assert len(written) == forms.output_idf_count(arguments) == 2
    assert all(name.startswith('model[CS_INT EN16798[CA_') for name in written)


# The window ----------------------------------------------------------------------------------------------------------

@pytest.fixture
def app():
    tk = pytest.importorskip('tkinter')
    root = None
    # Tcl sometimes fails to read its library files on Windows when many windows are opened in one process: another
    # attempt opens it
    for attempt in range(3):
        try:
            root = tk.Tk()
            break
        except tk.TclError as error:
            reason = error
    if root is None:
        pytest.skip(f'tkinter cannot open a window here: {reason}')
    root.withdraw()
    from accim.gui.app import AccimApp

    app = AccimApp(root)
    app.errors, app.infos, app.answers = [], [], []
    app.show_error = lambda title, message: app.errors.append(message)
    app.show_info = lambda title, message: app.infos.append(message)
    app.ask_yes_no = lambda title, message: app.answers.pop(0) if app.answers else False
    yield app
    app.close()


def test_the_window_gives_the_values_of_its_form(app, tmp_path):
    (tmp_path / 'model.idf').write_text('')

    app.folder.set(str(tmp_path))

    # The input IDFs of the new folder are listed and selected
    form = app.add_accis.form()
    assert form['folder'] == str(tmp_path) and form['idfs'] == ['model.idf']
    assert forms.add_accis_arguments(form) == forms.add_accis_arguments(_form(tmp_path))
    assert app.run.form()['folder'] == str(tmp_path)


def test_the_window_opens_with_the_size_of_its_fonts_within_the_screen():
    from accim.gui.app import _window_geometry

    def geometry(dpi, width, height):
        return _window_geometry(SimpleNamespace(winfo_fpixels=lambda inch: dpi, winfo_screenwidth=lambda: width,
                                                winfo_screenheight=lambda: height))

    assert geometry(96, 1920, 1080) == '1250x850'
    # The scaling of the screens of many laptops: with 1250 pixels, their fonts did not fit
    assert geometry(120, 1920, 1080) == '1562x980'
    assert geometry(144, 1920, 1080) == '1875x960+22+0'
    assert geometry(144, 2880, 1800) == '1875x1275'
    # A small screen; and the 72 pixels per inch of macOS, whose fonts are not smaller
    assert geometry(96, 1366, 768) == '1250x688+58+0' and geometry(96, 1024, 768) == '1024x688+0+0'
    assert geometry(72, 1440, 900) == '1250x820'


@pytest.mark.skipif(sys.platform != 'win32', reason='the fonts of the window are others')
def test_the_texts_of_the_tabs_are_whole_at_the_size_with_which_the_window_opens(app):
    # Until 2026-12-29, the first tab cut the names of the ventilation controls, beside their label, and a button
    import ctypes
    from tkinter import ttk

    # The widgets get their places when the window is shown: transparent, also to the mouse, and without the focus
    app.root.attributes('-alpha', 0.0, '-toolwindow', True)
    app.root.update_idletasks()
    ctypes.windll.user32.ShowWindow(int(app.root.wm_frame(), 16), 4)
    app.root.update()
    if app.root.winfo_width() < 1250:
        pytest.skip('the window does not fit in this screen')

    def widgets(parent):
        for child in parent.winfo_children():
            yield child
            yield from widgets(child)

    seen, cut = 0, []
    for name in app.notebook.tabs():
        app.notebook.select(name)
        app.root.update()
        tab = app.root.nametowidget(name)
        for widget in widgets(tab):
            if not isinstance(widget, (ttk.Label, ttk.Button, ttk.Checkbutton)):
                continue
            # Each frame between the widget and the tab can cut it
            right, frame = widget.winfo_rootx() + widget.winfo_width(), widget
            while frame is not tab:
                frame = frame.master
                right = min(right, frame.winfo_rootx() + frame.winfo_width())
            seen += 1
            if right < widget.winfo_rootx() + widget.winfo_reqwidth():
                cut.append((app.notebook.tab(name, 'text'), widget.cget('text')))
    assert seen > 300 and not cut


def test_the_fields_follow_the_script_type_and_the_comfort_standards(app):
    tab = app.add_accis

    tab.vars['script_type'].set('vrf_ac')
    assert tab.mixed_mode_widgets[0].instate(['disabled']) and not tab.supply_air.instate(['disabled'])
    assert all(widget.instate(['disabled']) for widget in tab.existing_hvac_widgets)
    assert str(tab.availability_combo.cget('state')) == 'disabled'
    tab.vars['script_type'].set('ex_mm')
    assert not tab.mixed_mode_widgets[0].instate(['disabled']) and tab.supply_air.instate(['disabled'])
    assert not any(widget.instate(['disabled']) for widget in tab.existing_hvac_widgets)
    # Any schedule of the model can be typed
    assert str(tab.availability_combo.cget('state')) == 'normal'
    assert tab.custom_widgets[0].instate(['disabled'])
    tab.standard_list.selection_set(len(tab.standards) - 1)
    tab.update_state()
    assert tab.selected_standards() == [1, 99] and not tab.custom_widgets[0].instate(['disabled'])
    assert '99 = CUSTOM' in tab.categories.cget('text')
    # The mode of the windows of mixed mode (since 2026-12-27): the box of the HVAC system off while the windows are open,
    # which is not checked, is enabled with 'default'
    states = {}
    for mode in forms.MIXED_MODE_CONTROLS:
        tab.vars['mixed_mode_control'].set(mode)
        states[mode] = tab.hvac_off_check.instate(['disabled'])
    assert states == {'default': False, 'rule': True}
    arguments = forms.add_accis_arguments(dict(tab.form(), folder='.', idfs=['model.idf']))
    assert arguments['mixed_mode_control'] == 'rule' and 'hvac_off_with_windows_open' not in arguments
    tab.vars['mixed_mode_control'].set('default')
    assert tab.form()['hvac_off_with_windows_open'] is False
    tab.vars['hvac_off_with_windows_open'].set(True)
    arguments = forms.add_accis_arguments(dict(tab.form(), folder='.', idfs=['model.idf']))
    assert arguments['hvac_off_with_windows_open'] is True
    # The options of the setpoints need the adaptive setpoint temperatures
    tab.vars['setpoint_type'].set('pmv')
    assert all(widget.instate(['disabled']) for widget in tab.existing_hvac_temperature_widgets)
    assert not tab.existing_hvac_widgets[-1].instate(['disabled'])
    # ... and so do the modes of the windows and the HVAC system off, which the form leaves out with the setpoints
    # based on the PMV
    tab.vars['mixed_mode_control'].set('rule')
    assert tab.hvac_off_check.instate(['disabled'])
    assert tab.form()['mixed_mode_control'] == 'default' and tab.vars['mixed_mode_control'].get() == 'rule'
    assert tab.form()['hvac_off_with_windows_open'] is False and tab.vars['hvac_off_with_windows_open'].get() is True
    tab.vars['setpoint_type'].set('temperature')
    tab.vars['script_type'].set('vrf_ac')
    assert tab.hvac_off_check.instate(['disabled'])
    arguments = forms.add_accis_arguments(dict(tab.form(), folder='.', idfs=['model.idf']))
    assert not {'mixed_mode_control', 'hvac_off_with_windows_open'} & set(arguments)


def test_the_window_gives_the_arguments_of_int_sun_2026_set(app, tmp_path):
    # Comfort standard 24 in AddAccis (since 2026-12-10): the list of the comfort standards has it, and the fields of
    # its arguments are enabled with it
    (tmp_path / 'model.idf').write_text('')
    app.folder.set(str(tmp_path))
    tab = app.add_accis
    assert len(tab.sun2026_widgets) == len(forms.SUN2026_FIELDS) == 4
    assert all(widget.instate(['disabled']) for widget in tab.sun2026_widgets)
    assert not set(forms.SUN2026_FIELDS) & set(forms.add_accis_arguments(tab.form()))

    tab.standard_list.selection_clear(0, 'end')
    tab.standard_list.selection_set([number for number, _ in tab.standards].index(24))
    tab.update_state()
    assert tab.selected_standards() == [24]
    assert not any(widget.instate(['disabled']) for widget in tab.sun2026_widgets)
    assert '24 = INT Sun, Brager & Schiavon 2026 (causal SET band): 80, 90' in tab.categories.cget('text')
    tab.vars['category'].set('80')
    tab.vars['comfort_mode'].set('1 2')
    for name, value in (('tsv_limit', '0.7'), ('set_offset', '2.5'), ('ems_slope', '0.9'),
                        ('static_heating_setpoint', '19')):
        tab.vars[name].set(value)
    arguments = forms.add_accis_arguments(tab.form())
    assert {name: arguments.get(name) for name in forms.SUN2026_FIELDS} == dict(
        tsv_limit=0.7, set_offset=2.5, ems_relaxation=None, ems_slope=0.9)
    assert arguments['comfort_standard'] == [24] and arguments['static_heating_setpoint'] == 19
    assert forms.output_idf_count(arguments) == 2
    # The table of the zones does not offer it (a zone cannot have it alone)
    assert not any(str(choice).startswith('24 ') for choice in forms.zone_field_choices('comfort_standard'))
    # The fields need the adaptive setpoint temperatures
    tab.vars['setpoint_type'].set('pmv')
    assert all(widget.instate(['disabled']) for widget in tab.sun2026_widgets)


def test_the_window_gives_the_arguments_of_the_existing_hvac_systems(app, tmp_path):
    (tmp_path / 'model.idf').write_text('')
    app.folder.set(str(tmp_path))
    tab = app.add_accis

    tab.vars['script_type'].set('ex_ac')
    tab.vars['existing_hvac_ideal_loads_backup'].set(True)
    tab.vars['existing_hvac_availability_schedule'].set('On 24/7')
    arguments = forms.add_accis_arguments(tab.form())
    assert arguments['existing_hvac_ideal_loads_backup'] is True
    assert arguments['existing_hvac_availability_schedule'] == 'On 24/7'
    assert arguments['existing_hvac_operative_temperature_control'] is True


def test_the_window_gives_the_outdoor_metric_of_the_custom_model(app, tmp_path, monkeypatch):
    from tkinter import filedialog

    (tmp_path / 'model.idf').write_text('')
    (tmp_path / 'weather.epw').write_text('')
    app.folder.set(str(tmp_path))
    tab = app.add_accis
    # Disabled without the custom model
    assert all(widget.instate(['disabled']) for widget in (tab.epw_entry, tab.epw_button))
    assert str(tab.metric_combo.cget('state')) == 'disabled'
    tab.standard_list.selection_set(len(tab.standards) - 1)
    tab.update_state()
    assert str(tab.metric_combo.cget('state')) == 'readonly' and not tab.epw_button.instate(['disabled'])
    assert list(tab.metric_combo.cget('values')) == list(forms.CUSTOM_OUTDOOR_METRICS)
    # The description of the metric chosen
    tab.vars['custom_outdoor_metric'].set('te_ref_nl')
    assert tab.metric_description.cget('text') == forms.CUSTOM_OUTDOOR_METRICS['te_ref_nl']
    monkeypatch.setattr(filedialog, 'askopenfilename', lambda **kwargs: str(tmp_path / 'weather.epw'))
    assert tab.choose_epw() is True
    arguments = forms.add_accis_arguments(tab.form())
    assert (arguments['custom_outdoor_metric'], arguments['epw']) == ('te_ref_nl', str(tmp_path / 'weather.epw'))


def test_the_window_gives_the_minimum_and_maximum_of_the_setpoints(app, tmp_path):
    (tmp_path / 'model.idf').write_text('')
    app.folder.set(str(tmp_path))
    tab = app.add_accis

    # The values of Table B.2 of EN 16798-1 fill both fields
    assert list(tab.table_b2_combo.cget('values')) == ['', *forms.EN16798_TABLE_B2_CHOICES]
    tab.table_b2.set('Office, category III: 19.0 / 27.0 °C')
    assert (tab.vars['heating_setpoint_minimum'].get(), tab.vars['cooling_setpoint_maximum'].get()) == ('19.0', '27.0')
    tab.vars['report_hours_below'].set('18 17')
    tab.vars['report_long_term_discomfort'].set(True)
    tab.vars['long_term_range'].set('Residential, category II: 20.0 / 26.0 °C')
    arguments = forms.add_accis_arguments(tab.form())
    assert (arguments['heating_setpoint_minimum'], arguments['cooling_setpoint_maximum']) == (19.0, 27.0)
    assert arguments['report_hours_below'] == [18, 17]
    assert arguments['report_long_term_discomfort'] is True
    assert arguments['long_term_range'] == ('en16798', 2, 'residential')
    # The PMV-based setpoints have neither minimum nor maximum, nor the long-term discomfort of the ACCIS: their fields
    # are disabled and left out
    tab.vars['setpoint_type'].set('pmv')
    assert all(widget.instate(['disabled']) for widget in tab.limit_widgets[1:])
    assert str(tab.table_b2_combo.cget('state')) == 'disabled'
    arguments = forms.add_accis_arguments(tab.form())
    assert 'heating_setpoint_minimum' not in arguments and arguments['report_hours_below'] == [18, 17]
    assert 'report_long_term_discomfort' not in arguments and 'long_term_range' not in arguments
    tab.vars['setpoint_type'].set('temperature')
    assert not tab.limit_widgets[1].instate(['disabled']) and not tab.limit_widgets[-1].instate(['disabled'])
    # A session file of the development of accim 1.2.0, with the old names of the fields (task H1)
    tab.restore({'heating_setpoint_floor': '18', 'cooling_setpoint_ceiling': '28'})
    assert (tab.vars['heating_setpoint_minimum'].get(), tab.vars['cooling_setpoint_maximum'].get()) == ('18', '28')
    app.parametric.restore({'parameters': [['heating_setpoint_floor', '18, 20'], ['comfort_mode', '3']]})
    assert app.parametric.parameter_rows() == [('heating_setpoint_minimum', '18, 20'), ('comfort_mode', '3')]


def test_the_window_gives_the_regimes_of_the_custom_model(app, tmp_path):
    from accim.sim.arguments import CustomRegime

    (tmp_path / 'model.idf').write_text('')
    app.folder.set(str(tmp_path))
    tab = app.add_accis
    regimes = tab.custom_widgets[-1]
    # Disabled without the custom model
    assert regimes.instate(['disabled'])
    tab.standard_list.selection_set(len(tab.standards) - 1)
    tab.update_state()
    assert not regimes.instate(['disabled'])
    tab.vars['custom_regimes'].set('cooling_season: 0.33 18.8 2 -3 10 30 10 30')
    arguments = forms.add_accis_arguments(tab.form())
    assert arguments['custom_regimes'] == [CustomRegime(0.33, 18.8, 2, -3, 10, 30, 10, 30, 'cooling_season')]
    # The PMV-based setpoints do not use the custom model: the field is disabled and left out
    tab.vars['setpoint_type'].set('pmv')
    assert regimes.instate(['disabled']) and tab.form()['custom_regimes'] == ''
    tab.vars['setpoint_type'].set('temperature')


def test_the_window_loads_comfort_standards_defined_by_their_data(app, tmp_path, monkeypatch):
    from accim.gui import app as app_module
    from accim.sim.standards import registered_comfort_standards, unregister_comfort_standard

    samples = REPO / 'accim' / 'sample_files' / 'comfort_standards'
    title = '101 = JPN Aqilah 2025 (dwellings, free-running)'
    (tmp_path / 'model.idf').write_text('')
    app.folder.set(str(tmp_path))
    tab = app.add_accis
    logged = []
    monkeypatch.setattr(app, 'log_text', logged.append)
    try:
        tab.standard_list.selection_clear(0, 'end')
        tab.standard_list.selection_set(2)
        # Cancelled
        monkeypatch.setattr(app_module.filedialog, 'askopenfilenames', lambda **kwargs: '')
        assert tab.load_comfort_standards() is False
        monkeypatch.setattr(app_module.filedialog, 'askopenfilenames',
                            lambda **kwargs: (str(samples / 'jpn_aqilah2025_fr.yaml'),))
        assert tab.load_comfort_standards() is True
        assert logged == [f'Comfort standards registered for this session: {title}\n']
        # The lists of the window have it, and the selection is kept
        assert tab.standards[-1] == (101, title) and tab.standard_list.get('end') == title
        assert tab.selected_standards() == [2]
        assert title in tab.zone_table.fields['comfort_standard'].cget('values')
        tab.standard_list.selection_set('end')
        tab.update_state()
        assert f'{title}: 90, 80' in tab.categories.cget('text')
        # The weather file begins its outdoor metric; the other fields of the custom model stay disabled
        assert not tab.epw_button.instate(['disabled']) and tab.custom_widgets[0].instate(['disabled'])
        (tmp_path / 'weather.epw').write_text('')
        tab.vars['epw'].set('weather.epw')
        arguments = forms.add_accis_arguments(tab.form())
        assert arguments['comfort_standard'] == [2, 101] and arguments['epw'] == str(tmp_path / 'weather.epw')
        # Loading it again replaces it
        assert tab.load_comfort_standards() is True and [n for n, _ in tab.standards].count(101) == 1
        # A file that is not valid is not loaded, and the message names it (Qatar without the keys that it did not have
        # before the data of section 6.3 of v04 of the proposals)
        import yaml

        incomplete = tmp_path / 'qat_incomplete.yaml'
        data = yaml.safe_load((samples / 'qat_indraganti2018_hvac.yaml').read_text(encoding='utf-8'))
        data.update(outdoor_metric=None, applicability=None, categories=None, comfort_modes=None)
        incomplete.write_text(yaml.safe_dump(data), encoding='utf-8')
        monkeypatch.setattr(app_module.filedialog, 'askopenfilenames', lambda **kwargs: (str(incomplete),))
        assert tab.load_comfort_standards() is False
        assert app.errors[-1].startswith('qat_incomplete.yaml: the keys')
        assert sorted(registered_comfort_standards()) == [101]
        # The session keeps the files loaded
        state = tab.state()
        assert state['comfort_standard_files'] == [str(samples / 'jpn_aqilah2025_fr.yaml')]
        assert state['comfort_standard'] == [2, 101]
    finally:
        for number in list(registered_comfort_standards()):
            unregister_comfort_standard(number)
    tab.refresh_standards()
    assert 101 not in [n for n, _ in tab.standards] and tab.selected_standards() == [2]
    # Opening the session loads them again, and selects them
    logged.clear()
    try:
        assert tab.restore(state) == []
        assert tab.selected_standards() == [2, 101] and logged == [
            f'Comfort standards registered for this session: {title}\n']
    finally:
        for number in list(registered_comfort_standards()):
            unregister_comfort_standard(number)
    tab.refresh_standards()
    # A session whose files are not found
    messages = tab.restore(dict(state, comfort_standard_files=[str(tmp_path / 'missing.yaml')]))
    assert messages == [f'Comfort standards of "1. Add the ACCIS": {tmp_path / "missing.yaml"} not found.',
                        'Comfort standards of "1. Add the ACCIS": 101 not found (load the YAML files of the comfort '
                        'standards defined by their data first).']
    assert tab.selected_standards() == [2]


def test_wrong_values_are_shown_and_nothing_runs(app, tmp_path):
    app.folder.set(str(tmp_path))  # no input IDFs

    assert app.add_accis.add() is False
    assert app.errors == ['idfs: select at least one input IDF.']
    assert app.run.run() is False and 'no IDFs or no EPWs' in app.errors[-1]


def test_the_tasks_print_in_the_log_and_cannot_ask_in_the_prompt(app, tmp_path):
    results, cwd = [], os.getcwd()

    def task():
        print('Hello from', os.path.basename(os.getcwd()))
        return 42

    app.execute('Task', str(tmp_path), task, on_done=results.append)
    app.execute('Question', str(tmp_path), lambda: input('Do you want to proceed? '))
    app.process_messages()

    log = app.log.get('1.0', 'end')
    assert f'Hello from {tmp_path.name}' in log and results == [42]
    assert len(app.errors) == 1 and 'cannot answer' in app.errors[0] and 'Do you want to proceed?' in app.errors[0]
    assert os.getcwd() == cwd and not app.busy
    # One task at a time
    app.busy = True
    assert app.run_task('Another task', str(tmp_path), task) is False and app.infos


def test_the_table_of_the_hours_within_the_setpoints(app, tmp_path):
    for name, within in (('a.csv', [1.0, 1.0]), ('b.csv', [1.0, 0.0])):
        pd.DataFrame({'Date/Time': ['01/01 01:00:00', '01/01 02:00:00'],
                      'EMS:Occupied Hours_ZONE1 [H](Hourly)': [1.0, 1.0],
                      'EMS:Occupied Comfortable Hours_No Applicability_ZONE1 [H](Hourly)': within}).to_csv(
            tmp_path / name, index=False)
    from accim.data.postprocessing.setpoint_hours import hours_within_setpoints

    app.hours.show(hours_within_setpoints(str(tmp_path)), 75)

    rows = [app.hours.tree.item(item, 'values') for item in app.hours.tree.get_children()]
    assert [row[1:] for row in rows] == [('100.0', '100.0', 'yes'), ('50.0', '50.0', 'no')]
    assert app.hours.result.get().startswith('1 of the 2 simulations reach 75')
    assert list(app.hours.summary.columns) == ['Source', 'Occupied Hours Within Setpoints_ZONE1 [%]',
                                               'Occupied Hours Within Setpoints_Building [%]', 'Reaches the minimum']


def test_the_tabs_of_the_window(app):
    assert [app.notebook.tab(tab, 'text') for tab in app.notebook.tabs()] == [
        '1. Add the ACCIS', '2. PMV-based setpoints', '3. Setpoints of a hook', '4. Rename the EPWs',
        '5. Run the simulations', '6. Hours within the setpoints', '7. Table and figures', '8. Parametric study']


def test_the_table_of_the_arguments_of_each_zone(app, tmp_path):
    (tmp_path / 'model.idf').write_text('')
    app.folder.set(str(tmp_path))
    tab = app.add_accis

    tab.zone_name.set('Block1:Zone2')
    tab.zone_text.set('comfort_standard=2, category=80')
    assert tab.set_zone()
    tab.zone_text.set('comfort_standard=2, category=90')
    assert tab.set_zone() and tab.zone_rows() == [('Block1:Zone2', 'comfort_standard=2, category=90')]
    tab.zone_text.set('comf_stand=2')
    assert not tab.set_zone() and "'comf_stand' is not an argument" in app.errors[-1]
    assert forms.add_accis_arguments(tab.form())['zone_arguments'] == {
        'Block1:Zone2': {'comfort_standard': 2, 'category': 90}}
    # With PMV setpoints, the arguments of the zones are disabled and not given
    tab.vars['setpoint_type'].set('pmv')
    assert tab.zone_combo.instate(['disabled']) and tab.form()['zone_arguments'] == []
    tab.vars['setpoint_type'].set('temperature')
    assert not tab.zone_combo.instate(['disabled']) and not tab.zone_combo.instate(['readonly'])
    tab.zone_tree.selection_set(tab.zone_tree.get_children())
    tab.remove_zones()
    assert tab.zone_rows() == []
    # Finding the zones needs a selected input IDF
    tab.idf_list.selection_clear(0, 'end')
    assert tab.find_zones() is False and app.errors[-1] == 'Select an input IDF first.'


def test_the_text_of_the_occupied_zones_of_a_model():
    from accim.gui import tasks

    assert tasks.occupied_zones_text('model.idf', ['Z1', 'Z2']) == 'The occupied zones of model.idf are: Z1, Z2'
    # accim cannot take a model without occupants
    assert tasks.occupied_zones_text('model.idf', []).startswith('model.idf has no occupied zones')


def test_the_fields_of_the_table_of_the_zones_in_the_window(app, tmp_path):
    (tmp_path / 'model.idf').write_text('')
    app.folder.set(str(tmp_path))
    tab = app.add_accis
    table = tab.zone_table

    table.zone.set('Block1:Zone1')
    table.vars['comfort_standard'].set('2 = INT ASHRAE55')
    # The categories and comfort modes are those of the comfort standard of the zone
    assert list(table.fields['category'].cget('values')) == ['', '80', '90']
    table.vars['category'].set('80')
    table.vars['comfort_mode'].set('3')
    table.other.set('setpoint_tolerance=0.25')
    assert tab.set_zone()
    assert tab.zone_rows() == [('Block1:Zone1', 'comfort_standard=2, category=80, comfort_mode=3, '
                                                'setpoint_tolerance=0.25')]
    # Selecting a row fills the fields
    table.clear_fields()
    tab.zone_tree.selection_set(tab.zone_tree.get_children()[0])
    table._selected()
    assert table.vars['comfort_standard'].get() == '2 = INT ASHRAE55' and table.vars['category'].get() == '80'
    assert table.other.get() == 'setpoint_tolerance=0.25'
    table.other.set('category=90')
    assert not tab.set_zone() and 'category is given twice' in app.errors[-1]
    # The HVAC mode and the ventilation control only in mixed mode, and they are not given otherwise
    tab.vars['script_type'].set('vrf_ac')
    assert table.fields['hvac_mode'].instate(['disabled']) and not table.fields['category'].instate(['disabled'])
    table.other.set('')
    table.vars['hvac_mode'].set('2 = Mixed mode')
    assert tab.set_zone() and 'hvac_mode' not in tab.zone_rows()[0][1]
    # Preview checks the zones with the output IDFs
    tab.vars['script_type'].set('vrf_mm')
    table.set_rows([('Block1:Zone1', 'comfort_standard=2')])
    tab.preview()
    assert 'category 3 is not a category of comfort_standard 2' in app.errors[-1]
    # The button of the comfort models shows the table of the zones
    tab.zone_button.invoke()


def test_add_accis_asks_after_the_estimated_size_of_the_results(app, tmp_path, monkeypatch):
    from accim.sim import accis

    (tmp_path / 'model.idf').write_text('')
    app.folder.set(str(tmp_path))
    _synchronous(app)
    received, questions, answers = [], [], [True, False]

    class FakeAddAccis:
        def __init__(self, **kwargs):
            received.append(kwargs)
            print('The list of output IDFs is going to be:\nmodel[CS_INT EN16798.idf')
            print('And the total number of output IDFs is going to be 1')
            print('The estimated size of the results of each simulation of the output IDFs, from their outputs '
                  '(without simulating them):\n    model (1 output IDF): 30.0 MB per simulation')
            written = input('Do you still want to run ACCIS? [y/n]: ') == 'y'
            self.output_idfs = {'model[CS_INT EN16798.idf': 'path'} if written else {}

    monkeypatch.setattr(accis, 'AddAccis', FakeAddAccis)
    app.ask_yes_no = lambda title, message: questions.append(message) or answers.pop(0)

    assert app.add_accis.add()

    # The window asks after AddAccis has printed the estimated size of the results
    assert received[0]['confirm'] is None and len(questions) == 1
    assert questions[0].startswith('And the total number of output IDFs is going to be 1\nThe estimated size')
    assert '30.0 MB per simulation' in questions[0]
    assert questions[0].endswith(f'Write the output IDFs in {tmp_path}?')
    assert app.infos == ['1 output IDFs have been written.']
    # The answer no writes nothing
    assert app.add_accis.add()
    log = app.log.get('1.0', 'end')
    assert len(app.infos) == 1 and 'No output IDF has been written.' in log
    assert 'Do you still want to run ACCIS? [y/n]: n' in log


def test_a_task_asks_in_the_window_and_waits_for_the_answer(app):
    import threading

    app.answers = [True]
    results = []
    thread = threading.Thread(target=lambda: results.append(app.ask_from_task('Question', 'Go on?')))
    thread.start()
    for _ in range(500):
        app.process_messages()
        thread.join(0.01)
        if not thread.is_alive():
            break

    assert results == [True] and app.answers == []


def test_the_question_before_writing_the_output_idfs():
    pytest.importorskip('tkinter')
    from accim.gui.app import _write_question

    printed = ('Starting with file:\nAnd the total number of output IDFs is going to be 2\nThe estimated size:\n'
               '    m (2 output IDFs): 30 MB\n')
    assert _write_question(printed, 'C:/work', 2) == ('And the total number of output IDFs is going to be 2\nThe '
                                                     'estimated size:\n    m (2 output IDFs): 30 MB\n\nWrite the '
                                                     'output IDFs in C:/work?')
    assert _write_question('', 'C:/work', 3) == ('AddAccis is going to write 3 output IDFs.\n\nWrite the output IDFs '
                                                 'in C:/work?')
    many = 'And the total number of output IDFs is going to be 1\n' + '\n'.join(f'line {i}' for i in range(50))
    assert _write_question(many, 'C:/work', 1).splitlines()[30] == '... (see the log)'


def test_the_ems_code_of_the_setpoints_in_a_window(app, tmp_path):
    app.folder.set(str(tmp_path))
    _synchronous(app)
    tab = app.add_accis

    assert tab.show_ems_code()

    window = tab.ems_code_window
    assert '1 = INT EN16798: category 3, comfort mode 3' in window.text.get('1.0', 'end')
    assert window.save(str(tmp_path / 'code.txt'))
    assert (tmp_path / 'code.txt').read_text(encoding='utf-8') == window.content and 'ComfStand' in window.content
    window.window.destroy()
    tab.vars['setpoint_type'].set('pmv')
    assert tab.ems_code_button.instate(['disabled'])
    assert tab.show_ems_code() is False and 'adaptive setpoint temperatures' in app.errors[-1]


def test_the_size_of_the_results_in_the_window(app, tmp_path, monkeypatch):
    from accim.gui import tasks

    app.folder.set(str(tmp_path))
    _synchronous(app)
    received = []
    monkeypatch.setattr(tasks, 'results_size', lambda arguments: received.append(arguments) or (None, 'About 30 MB.'))
    app.run.vars['simulate'].set(True)

    assert app.run.estimate_size()

    assert received == [dict(simulate=True, only_accim_idfs=True, processes=2)]
    assert app.run.size.get() == 'About 30 MB.'
    # Another folder or other IDFs forget it
    app.folder_changed()
    assert app.run.size.get() == ''


def test_the_hours_within_the_setpoints_of_some_zones(app, tmp_path):
    summary = _hours_summary(tmp_path / 'hours')

    app.hours.zones.set('zone1')
    app.hours.show(summary, 75)

    assert app.hours.result.get().startswith('1 of the 2 simulations reach 75') and '(zone1)' in app.hours.result.get()
    assert app.hours.shown['zones'] == ['zone1']
    app.hours.zones.set(' , ')
    app.hours.show(summary, 75)
    assert 'enter building, all, or the zones' in app.errors[-1]


def test_the_window_explains_the_energyplus_version_of_eppy(app, tmp_path):
    def task():
        raise ValueError('eppy is already using the IDD ... Use a new Python session for the models of other '
                         'EnergyPlus versions.')

    app.execute('Task', str(tmp_path), task)
    app.process_messages()

    assert 'save the session, close the window, open it again and open the session' in app.errors[-1]


def test_the_tab_of_the_apmv_setpoints(app, tmp_path):
    (tmp_path / 'model.idf').write_text('')
    app.folder.set(str(tmp_path))
    tab = app.apmv

    assert tab.vars['idf'].get() == 'model.idf'
    assert forms.apmv_arguments(tab.form()) == forms.apmv_arguments(_apmv_form(tmp_path))
    tab.vars['add_vrf_system'].set(False)
    tab.update_state()
    assert tab.supply_air.instate(['disabled'])
    tab.vars['pmv_cooling_setpoint'].set('x')
    assert tab.apply() is False and "'x' is not a number" in app.errors[-1]
    tab.vars['pmv_cooling_setpoint'].set('0.5')
    # The setpoints of some zones
    tab.zone_table.zone.set('Block1:Zone1')
    tab.zone_table.vars['pmv_cooling_setpoint'].set('0.7')
    tab.zone_table.other.set('cooling_setpoint_tolerance_cooling_season=-0.2')
    assert tab.zone_table.set_zone()
    assert tab.state()['zone_setpoints'] == [('Block1:Zone1', 'pmv_cooling_setpoint=0.7, '
                                                              'cooling_setpoint_tolerance_cooling_season=-0.2')]
    arguments = forms.apmv_arguments(tab.form())
    assert arguments['apmv']['pmv_cooling_setpoint'] == {'Block1:Zone1': 0.7}
    assert arguments['apmv']['default_pmv_cooling_setpoint'] == 0.5
    tab.zone_table.other.set('activity_level=100')
    assert not tab.zone_table.set_zone() and "'activity_level' is not a PMV-based setpoint of a zone" in app.errors[-1]
    # The box of Method C of CEN/TR 16798-2
    assert tab.vars['report_ppd_weighted_hours'].get() is False
    tab.vars['report_ppd_weighted_hours'].set(True)
    assert forms.apmv_arguments(tab.form())['apmv']['report_ppd_weighted_hours'] is True
    tab.vars['idf'].set('')
    assert tab.find_zones() is False and app.errors[-1] == 'Choose the input IDF first.'


def test_the_tab_enables_the_fields_of_the_index(app, tmp_path):
    (tmp_path / 'model.idf').write_text('')
    app.folder.set(str(tmp_path))
    tab = app.apmv

    def enabled(widget):
        return not widget.instate(['disabled'])

    assert enabled(tab.setpoint_entries['adaptive_coefficient_cooling'])
    assert not enabled(tab.setpoint_entries['expectancy_factor']) and not any(map(enabled, tab.epmv_checks))
    assert all(map(enabled, tab.apmv_combos))
    # An entry of the catalogue fills the coefficients
    tab.vars['adaptive_coefficients'].set('yao2009_chongqing_classrooms')
    tab.fill_coefficients()
    assert tab.vars['adaptive_coefficient_cooling'].get() == '0.293'
    assert tab.vars['adaptive_coefficient_heating'].get() == '-0.125'
    assert 'Chongqing' in tab.coefficients_note.cget('text')
    tab.vars['adaptive_coefficient_by'].set('pmv_sign')
    assert forms.apmv_arguments(tab.form())['apmv']['adaptive_coefficient_by'] == 'pmv_sign'
    tab.vars['index'].set('epmv')
    tab.update_state()
    assert not any(map(enabled, tab.apmv_combos))
    assert not enabled(tab.setpoint_entries['adaptive_coefficient_heating'])
    assert enabled(tab.setpoint_entries['expectancy_factor']) and all(map(enabled, tab.epmv_checks))
    assert enabled(tab.setpoint_entries['pmv_cooling_setpoint'])
    # The table of the zones: the fields of the index only
    assert not enabled(tab.zone_table.fields['adaptive_coefficient_cooling'])
    assert enabled(tab.zone_table.fields['expectancy_factor'])
    tab.zone_table.zone.set('Block1:Zone1')
    tab.zone_table.vars['expectancy_factor'].set('0.6')
    assert tab.zone_table.set_zone()
    tab.vars['metabolic_correction'].set(True)
    arguments = forms.apmv_arguments(tab.form())
    assert arguments['output_idf'] == 'model_ePMV.idf' and arguments['apmv']['metabolic_correction'] is True
    assert arguments['apmv']['expectancy_factor'] == {'Block1:Zone1': 0.6}
    tab.vars['index'].set('pmv')
    tab.update_state()
    assert not enabled(tab.setpoint_entries['expectancy_factor']) and not any(map(enabled, tab.epmv_checks))
    assert tab.state()['index'] == 'pmv'


def test_the_tab_enables_the_fields_of_mixed_mode_with_its_box(app, tmp_path, monkeypatch):
    from accim.gui import tasks
    from accim.sim import accis, apmv

    (tmp_path / 'model.idf').write_text('')
    app.folder.set(str(tmp_path))
    _synchronous(app)
    tab = app.apmv
    fields = ('mixed_mode_control', 'ventilation_control', *forms.PMV_MIXED_MODE_FIELDS)
    defaults = {name: forms.APMV_DEFAULTS[name] for name in fields}
    calls = []
    monkeypatch.setattr(accis, 'load_idf', lambda idf, version: _Building())
    for name in ('add_vrf_system', 'apply_apmv_setpoints'):
        monkeypatch.setattr(apmv, name, lambda b, _name=name, **kwargs: calls.append((_name, kwargs)))

    def disabled(widgets=None):
        return [bool(widget.instate(['disabled'])) for widget in
                ((*tab.mixed_mode_widgets, *tab.opening_factor_widgets) if widgets is None else widgets)]

    # The box of mixed mode is not checked: what decides when the windows open, how much they open and the fields of the
    # windows, with their defaults, are disabled, and the form gives none of their arguments
    assert tab.vars['mixed_mode'].get() is False and not tab.mixed_mode_check.instate(['disabled'])
    assert len(tab.mixed_mode_widgets) == 5 and len(tab.opening_factor_widgets) == 3
    assert len(disabled()) == len(fields) == 8 and all(disabled())
    assert list(tab.mixed_mode_widgets[0].cget('values')) == list(forms.MIXED_MODE_CONTROLS)
    assert [int(value) for value in tab.mixed_mode_widgets[1].cget('values')] == [2, 4]
    assert {name: tab.vars[name].get() for name in fields} == defaults
    assert _mixed_mode(forms.apmv_arguments(tab.form())['apmv']) == {}
    # The box enables them, but those of the opening factor, which the automatic opening does not use, and the form
    # gives the arguments of the windows, and 'rule' and ventilation control 2, which enables them, if they are chosen
    # (from the lists: no other text can be typed)
    tab.mixed_mode_check.invoke()
    assert tab.vars['mixed_mode'].get() is True and tab.vars['ventilation_control'].get() == '4'
    assert not any(disabled(tab.mixed_mode_widgets)) and all(disabled(tab.opening_factor_widgets))
    assert _mixed_mode(forms.apmv_arguments(tab.form())['apmv']) == _PMV_WINDOWS
    tab.vars['max_wind_speed'].set('6')
    assert {str(widget.cget('state')) for widget in tab.mixed_mode_widgets[:2]} == {'readonly'}
    tab.vars['mixed_mode_control'].set('rule')
    tab.vars['ventilation_control'].set('2')
    assert not any(disabled())
    expected = dict(_PMV_WINDOWS_BY_TEMPERATURES, max_wind_speed=6, mixed_mode_control='rule')
    assert _mixed_mode(forms.apmv_arguments(tab.form())['apmv']) == expected
    # A wrong value is shown, and nothing runs
    tab.vars['min_opening_factor'].set('2')
    assert tab.apply() is False and app.errors[-1] == 'min_opening_factor must be 1 or less, not 2.' and not calls
    tab.vars['min_opening_factor'].set('0.25')
    # The task calls the function of the index with them
    app.answers = [True]
    assert tab.apply() and app.infos[-1] == 'model_aPMV.idf has been written.' and len(app.errors) == 1
    assert calls[-1][0] == 'apply_apmv_setpoints' and _mixed_mode(calls[-1][1]) == expected
    # The values of the form in the sessions
    state = tab.state()
    assert state['mixed_mode'] is True and (state['max_wind_speed'], state['mixed_mode_control'],
                                            state['ventilation_control']) == ('6', 'rule', '2')
    # Without the box, its fields are disabled again (they keep their values): the function of the index is called as
    # before
    tab.mixed_mode_check.invoke()
    assert tab.vars['mixed_mode'].get() is False and all(disabled())
    assert tab.vars['mixed_mode_control'].get() == 'rule'
    app.answers = [True]
    assert tab.apply() and _mixed_mode(calls[-1][1]) == {} and len(calls) == 4
    # A session with mixed mode enables them, and one that was saved with ventilation control 2 has it whatever the
    # window has now, also if its form did not have that field yet (2026-12-24 to 2026-12-28)
    assert tab.restore(state) == [] and tab.state() == state and not any(disabled())
    session = copy.deepcopy(app.session_objects())
    for saved in (session, copy.deepcopy(session)):
        if saved is not session:
            del saved[tasks.SESSION_FORMS]['apmv']['ventilation_control']
        tab.vars['ventilation_control'].set('4')
        assert all(disabled(tab.opening_factor_widgets))
        app.restore_session(saved)
        assert tab.state() == state and not any(disabled())
    assert 'fields of "2. PMV-based setpoints"' not in app.log.get('1.0', 'end')
    # ... and a session of before these fields gives them their defaults, without mixed mode
    for name in ('mixed_mode', *fields):
        del session[tasks.SESSION_FORMS]['apmv'][name]
    app.restore_session(session)
    assert tab.vars['mixed_mode'].get() is False and all(disabled())
    assert {name: tab.vars[name].get() for name in fields} == defaults
    assert (f'these fields of "2. PMV-based setpoints", which get their defaults: {", ".join(fields)}, mixed_mode.'
            in app.log.get('1.0', 'end'))


def test_the_tab_of_the_setpoints_of_the_hooks(app, tmp_path):
    for name in ('model.idf', 'model[x.idf'):
        (tmp_path / name).write_text('')
    app.folder.set(str(tmp_path))
    tab = app.hook_setpoints

    def enabled(name):
        return not tab.fields[name].instate(['disabled'])

    # The output IDFs of accim come first in the list
    assert list(tab.idf_combo.cget('values')) == ['model[x.idf', 'model.idf'] and tab.vars['idf'].get() == 'model[x.idf'
    assert forms.hook_setpoints_arguments(tab.form()) == forms.hook_setpoints_arguments(_hook_form(tmp_path))
    # The fields of the function of the setpoints only, with what they are and their defaults
    assert set(tab.fields) == set(forms.HOOK_SETPOINT_FIELDS) | set(forms.HOOK_SETPOINT_OPTIONS)
    for setpoints, fields in forms.HOOK_SETPOINT_PARAMETERS.items():
        tab.vars['setpoints'].set(setpoints)
        tab.update_state()
        assert {name for name in tab.fields if enabled(name)} == set(fields), setpoints
        assert tab.note.cget('text').startswith(f'{forms.HOOK_SETPOINT_FUNCTIONS[setpoints]}: ')
    assert 'tolerance_k 0.05' in tab.note.cget('text')
    tab.vars['setpoints'].set('athb')
    tab.update_state()
    assert 'Defaults: cooling_setpoint 0.5, heating_setpoint -0.5, met 1.1, clo adaptive' in tab.note.cget('text')
    # A wrong value is shown, and nothing runs
    tab.vars['met'].set('x')
    assert tab.apply() is False and app.errors[-1] == "met: 'x' is not a number."
    tab.vars['met'].set('people')
    tab.frequencies['timestep'].set(True)
    tab.vars['occupant_outputs'].set(True)
    arguments = forms.hook_setpoints_arguments(tab.form())
    assert arguments['hook'] == {'met': None, 'output_frequencies': ['timestep']} and arguments['occupant_outputs']
    # The question before writing; without a yes, nothing runs
    assert tab.apply() is False and not app.busy
    # The values of the form in the sessions
    state = tab.state()
    assert state['met'] == 'people' and state['output_frequencies'] == ['timestep'] and state['occupant_outputs']
    tab.vars['met'].set('')
    tab.vars['setpoints'].set('pmv')
    tab.frequencies['timestep'].set(False)
    assert tab.restore(state) == []
    assert tab.state() == state and enabled('clo') and not enabled('method')
    assert tab.restore(dict(state, idf='gone.idf')) == [
        'IDF of "3. Setpoints of a hook": gone.idf not found in the working folder.']


def test_the_tab_of_rename_epw_files(app, tmp_path, monkeypatch):
    import accim.data.epw_names as epw_names

    monkeypatch.setattr(epw_names, 'nominatim_geocoder', lambda latitude, longitude: None)
    header = 'LOCATION,SEVILLA,-,ESP,IWEC Data,083910,37.42,-5.90,1.0,31.0\n'
    for name in ('a.epw', 'b_RCP85_2050.epw'):
        (tmp_path / name).write_text(header)
    app.folder.set(str(tmp_path))
    tab = app.rename_epws
    tab.cities.insert('1.0', 'a = Granada')

    form = tab.form()
    assert form['epws'] == ['a.epw', 'b_RCP85_2050.epw']
    assert forms.rename_epws_arguments(form)['rename_city_dict'] == {'a': 'Granada'}
    # The task asks no questions: the interface has no answers for it, and input() stops it
    captured = {}
    monkeypatch.setattr(app, 'run_task', lambda title, folder, function, on_done=None, answers=None:
                        captured.update(function=function, answers=answers) or True)
    app.answers = [True]
    assert tab.rename() and captured['answers'] is None

    app.execute('Rename the EPWs', str(tmp_path), captured['function'])
    app.process_messages()
    assert not app.errors
    assert 'a.epw -> Spain_Granada_Present.epw' in app.log.get('1.0', 'end')
    assert (tmp_path / 'Spain_Granada_Present.epw').read_text() == header
    assert (tmp_path / 'Spain_Sevilla_RCP85-2050.epw').read_text() == header

    # What cannot be renamed is an error of the task, not a question
    app.execute('Rename the EPWs', str(tmp_path), captured['function'])
    app.process_messages()
    assert 'already exist' in app.errors[-1]

    # Another folder of the copies, or replacing the files, which the question says
    questions = []
    monkeypatch.setattr(app, 'ask_yes_no', lambda title, message: questions.append(message) or True)
    _select_only(tab.epw_list, ['a.epw'])
    tab.vars['output_dir'].set('renamed')
    assert tab.rename() and questions[-1].endswith('with their new names to renamed?')
    app.execute('Rename the EPWs', str(tmp_path), captured['function'])
    assert (tmp_path / 'renamed' / 'Spain_Granada_Present.epw').read_text() == header
    tab.vars['output_dir'].set('')
    tab.vars['overwrite'].set(True)
    (tmp_path / 'Spain_Granada_Present.epw').write_text('old')
    assert tab.rename() and 'already have these names will be replaced' in questions[-1]
    app.execute('Rename the EPWs', str(tmp_path), captured['function'])
    app.process_messages()
    assert len(app.errors) == 1 and (tmp_path / 'Spain_Granada_Present.epw').read_text() == header
    # They are among the fields of the sessions
    assert tab.state()['overwrite'] is True and tab.restore({'output_dir': 'x', 'overwrite': False}) == []
    assert (tab.form()['output_dir'], tab.form()['overwrite']) == ('x', False)


def _select_only(listbox, items):
    listbox.selection_clear(0, 'end')
    for index, item in enumerate(listbox.get(0, 'end')):
        if item in items:
            listbox.selection_set(index)


def test_the_lists_keep_the_files_chosen_when_the_same_folder_is_listed_again(app, tmp_path):
    for name in ('a.idf', 'b.idf', 'a.epw', 'b.epw'):
        (tmp_path / name).write_text('')
    app.folder.set(str(tmp_path))
    _select_only(app.add_accis.idf_list, ['b.idf'])
    (tmp_path / 'b_aPMV.idf').write_text('')
    (tmp_path / 'c.epw').write_text('')

    # As when a task ends
    app.folder_changed()

    assert app.add_accis.form()['idfs'] == ['b.idf']
    # All were selected, and all are
    assert app.rename_epws.form()['epws'] == app.parametric.form()['epws'] == ['a.epw', 'b.epw', 'c.epw']
    # All those of another folder, although it has files with the same names
    (tmp_path / 'other').mkdir()
    for name in ('a.idf', 'b.idf'):
        (tmp_path / 'other' / name).write_text('')
    app.folder.set(str(tmp_path / 'other'))
    assert app.add_accis.form()['idfs'] == ['a.idf', 'b.idf']


def test_the_errors_of_the_tasks_are_shown_and_the_window_goes_on(app, tmp_path):
    (tmp_path / 'model.idf').write_text('')
    app.folder.set(str(tmp_path))
    app.busy = True

    def failed_simulations():
        (tmp_path / 'other.idf').write_text('')
        raise RuntimeError('3 of 8 simulations failed:\n' + '\n'.join(f'line {i} ' + 'x' * 50 for i in range(200)))

    app.execute('Run', str(tmp_path), failed_simulations)
    app.process_messages()

    # A dialog that fits in the screen, with the whole error in the log; and the files written are listed
    assert app.errors[-1].startswith('Run failed:\n\n3 of 8 simulations failed:') and 'see the log' in app.errors[-1]
    assert len(app.errors[-1]) < 2500 and len(app.errors[-1].splitlines()) < 30
    assert 'line 199' in app.log.get('1.0', 'end')
    assert app.add_accis.form()['idfs'] == ['model.idf', 'other.idf'] and not app.busy

    # What is not an Exception does not leave the window waiting
    def leave():
        raise SystemExit

    app.busy = True
    app.execute('Task', str(tmp_path), leave)
    app.process_messages()
    assert app.errors[-1] == 'Task failed:\n\nSystemExit' and not app.busy

    # The message of a KeyError, without the quotes and the escapes of its repr
    def key_error():
        raise KeyError("the parameter 'x'\nis not valid")

    app.execute('Task', str(tmp_path), key_error)
    app.process_messages()
    assert app.errors[-1] == "Task failed:\n\nthe parameter 'x'\nis not valid"


def test_an_error_after_a_task_does_not_stop_the_window(app, tmp_path):
    def on_done(result):
        raise ValueError('The table has no columns')

    app.execute('Task', str(tmp_path), lambda: 1, on_done=on_done)
    app.poll()
    app.execute('Task', str(tmp_path), lambda: print('another task'))
    app.poll()

    assert 'The table has no columns' in app.errors[-1] and 'another task' in app.log.get('1.0', 'end')


def test_the_errors_of_the_buttons_are_shown(app, tmp_path, monkeypatch):
    import tkinter as tk

    import accim.gui.app as app_module

    def to_csv(*args, **kwargs):
        raise PermissionError(13, 'Permission denied', 'accim_parametric_results.csv')

    app.parametric.show_results(pd.DataFrame({'custom_slope': [0.3]}))
    monkeypatch.setattr(pd.DataFrame, 'to_csv', to_csv)
    monkeypatch.setattr(app_module.filedialog, 'asksaveasfilename', lambda **kwargs: str(tmp_path / 'results.csv'))

    button = tk.Button(app.root, command=app.parametric.export)
    button.invoke()

    assert 'Permission denied' in app.errors[-1] and 'PermissionError' in app.log.get('1.0', 'end')


def test_a_warning_is_shown_in_each_task(app, tmp_path, monkeypatch):
    import sys
    import warnings

    def task():
        warnings.warn('The floor areas are halved', UserWarning)

    # pytest keeps the warnings: here, they are written as Python does
    monkeypatch.setattr(warnings, 'showwarning', lambda message, category, filename, lineno, file=None, line=None:
                        sys.stderr.write(warnings.formatwarning(message, category, filename, lineno, line)))
    with warnings.catch_warnings():
        warnings.simplefilter('default')
        for _ in range(2):
            app.execute('Table', str(tmp_path), task)
    app.process_messages()

    assert app.log.get('1.0', 'end').count('UserWarning: The floor areas are halved') == 2


def test_the_warnings_of_the_simulations_are_shown(app, tmp_path, monkeypatch):
    import warnings

    import accim.run

    received = []

    def run_ep(**kwargs):
        received.append(kwargs)
        warnings.warn('1 of 1 simulations ended without errors but wrote no CSV file', UserWarning)

    monkeypatch.setattr(accim.run, 'run_ep', run_ep)
    for name in ('model[CS_1.idf', 'a.epw'):
        (tmp_path / name).write_text('')
    app.folder.set(str(tmp_path))
    _synchronous(app)
    app.answers = [True]

    assert app.run.run()

    assert received[0] == forms.run_ep_arguments(app.run.form())
    assert set(received[0]) <= set(inspect.signature(accim.run.run.run_ep).parameters)
    assert 'wrote no CSV file' in app.errors[-1]


@pytest.mark.parametrize('backend', ['ems', 'api'])
def test_the_question_of_the_simulations_with_accents_in_their_names(app, tmp_path, backend):
    # Until 2026-12-31, it said that EnergyPlus does not write their results as it should, and to rename the files
    questions = []
    app.ask_yes_no = lambda title, message: questions.append(message)
    folder = tmp_path / 'Año'
    folder.mkdir()
    for name in ('Cádiz[CS_1.idf', 'model[CS_1.idf', 'Málaga.epw'):
        (folder / name).write_text('Version, 25.1;')
    app.folder.set(str(folder))
    app.run.vars['backend'].set(backend)
    assert not app.run.run()
    assert questions == [f'Run 2 simulations in {folder}?']


def test_the_failed_simulations_of_the_parametric_study_are_shown(app, tmp_path, monkeypatch):
    from accim.gui import tasks

    for name in ('model.idf', 'a.epw'):
        (tmp_path / name).write_text('')
    app.folder.set(str(tmp_path))
    _synchronous(app)
    tab = app.parametric
    tab.parameter_name.set('category')
    tab.parameter_values.set('1, 2')
    assert tab.set_parameter()
    results = pd.DataFrame({'category': [1, 2], 'Heating:Electricity': [1.0, None],
                            'simulation_error': [None, 'RuntimeError: a severe error']})
    monkeypatch.setattr(tasks, 'parametric_study', lambda arguments: results)
    app.answers = [True]

    assert tab.run()

    assert '1 of the 2 simulations failed' in app.errors[-1] and 'a severe error' in app.errors[-1]
    assert '(1 failed' in tab.count.get()
    # The results without failed simulations do not have the column
    tab.show_results(results.drop(columns='simulation_error'))
    assert 'failed' not in tab.count.get()


# Closing the window --------------------------------------------------------------------------------------------------

def _wait_for(condition, seconds=20):
    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        time.sleep(0.05)
    return condition()


@pytest.fixture
def closing_app(app, monkeypatch):
    """The window, whose root is not destroyed (the fixture of the window closes it at the end)."""
    destroy, destroyed = app.root.destroy, []
    monkeypatch.setattr(app.root, 'destroy', lambda: destroyed.append(True))
    app.destroyed = destroyed
    yield app
    app.closed = False
    app._after = app.root.after(100, app.poll)
    app.root.destroy = destroy


def test_closing_the_window_asks_while_a_task_runs(closing_app, tmp_path):
    app, questions, answers = closing_app, [], [False, True]
    app.ask_yes_no = lambda title, message: questions.append(message) or answers.pop(0)
    ended = []

    def task():
        try:
            while True:
                time.sleep(0.01)
        finally:
            ended.append(os.getcwd())

    cwd = os.getcwd()
    assert app.run_task('Table', str(tmp_path), task)

    # No: the task goes on, and the window stays
    assert app.close() is False
    assert 'A task is running: Table.' in questions[0] and app.task_running() and not app.destroyed and not ended

    # Yes: the task stops before the window is closed
    assert app.close() is True
    assert len(questions) == 2 and not app.task_running() and app.destroyed and ended == [str(tmp_path)]
    assert os.getcwd() == cwd


def test_closing_the_window_does_not_ask_without_a_task(closing_app, tmp_path):
    app, questions = closing_app, []
    app.ask_yes_no = lambda title, message: questions.append(message) or False
    app.execute('Task', str(tmp_path), lambda: 1)
    app.process_messages()

    assert app.close() is True and app.destroyed and not questions


def test_closing_the_window_ends_the_simulations_and_starts_no_others(closing_app, tmp_path):
    import subprocess
    import sys
    from concurrent.futures import ThreadPoolExecutor

    from accim.gui import tasks

    app = closing_app
    app.answers = [True]
    # A process that was there before the task goes on, with the one that it launches during the task (it ends both
    # when the test asks)
    launcher = tmp_path / 'launcher.py'
    launcher.write_text('import pathlib, subprocess, sys, time\n'
                        'here = pathlib.Path(__file__).parent\n'
                        '(here / "ready").touch()\n'
                        'while not (here / "go").exists():\n'
                        '    time.sleep(0.05)\n'
                        'child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])\n'
                        '(here / "launched").touch()\n'
                        'end = time.time() + 120\n'
                        'while not (here / "stop").exists() and time.time() < end:\n'
                        '    time.sleep(0.05)\n'
                        'alive = child.poll() is None\n'
                        'child.kill()\n'
                        'sys.exit(0 if alive else 3)\n', encoding='utf-8')
    other = subprocess.Popen([sys.executable, str(launcher)])
    # Each simulation launches another program with a shell, as EnergyPlus launches ReadVarsESO
    (tmp_path / 'simulation.py').write_text(
        'import subprocess, sys\n'
        'subprocess.run(f\'"{sys.executable}" program.py {sys.argv[1]}\', shell=True)\n', encoding='utf-8')
    (tmp_path / 'program.py').write_text(
        'import os, sys, time\n'
        'open("writing", "w").write(str(os.getpid()))\n'
        'os.replace("writing", f"started_{sys.argv[1]}")\n'
        'time.sleep(120)\n', encoding='utf-8')

    def simulate(number):
        return subprocess.run([sys.executable, 'simulation.py', str(number)], cwd=tmp_path).returncode

    def task():
        # As the simulations of the backend of the API: the thread waits for each result without a limit
        with ThreadPoolExecutor(max_workers=1) as pool:
            futures = [pool.submit(simulate, number) for number in range(3)]
            try:
                return [future.result() for future in futures]
            except BaseException:
                pool.shutdown(wait=False, cancel_futures=True)
                raise

    try:
        assert _wait_for((tmp_path / 'ready').exists)
        assert app.run_task('Run the simulations', str(tmp_path), task)
        (tmp_path / 'go').touch()
        assert _wait_for((tmp_path / 'started_0').exists) and _wait_for((tmp_path / 'launched').exists)

        assert app.close() is True

        assert not app.task_running()
        assert not (tmp_path / 'started_2').exists()
        programs = {int(path.read_text()) for path in tmp_path.glob('started_*')}
        assert _wait_for(lambda: not programs & {process.pid for process in tasks._processes()})
        assert app._processes.find() == []
    finally:
        (tmp_path / 'stop').touch()
        code = other.wait(timeout=30)
    # Neither the process of before nor the one that it launched has been ended
    assert code == 0


class _FakeSystem:
    """The processes of a system that is not this one, whose number 1000 is that of the window: (number, parent, name
    of the program, seconds between the window and its creation; None if it cannot be read)."""

    def __init__(self, monkeypatch, *processes):
        from accim.gui import tasks

        self.start = time.time() - 1000
        self.table, self.ended, self.when_ended = {}, [], {}
        self.add(1000, 1, 'python.exe', 0)
        self.add(*processes)
        monkeypatch.setattr(tasks, 'os', SimpleNamespace(getpid=lambda: 1000, path=os.path))
        monkeypatch.setattr(tasks, '_processes', lambda: list(self.table.values()))
        monkeypatch.setattr(tasks, '_end_process', self._end)

    def add(self, *processes):
        from accim.gui import tasks

        if processes and not isinstance(processes[0], tuple):
            processes = (processes,)
        for pid, parent, name, created in processes:
            self.table[pid] = tasks._Process(pid, parent, name, None if created is None else self.start + created)

    def _end(self, process):
        assert self.table[process.pid] == process
        self.when_ended.get(process.pid, lambda: None)()
        del self.table[process.pid]
        self.ended.append(process.pid)


def test_the_processes_of_a_task_are_the_whole_tree_of_its_programs(monkeypatch):
    from accim.gui import tasks

    system = _FakeSystem(monkeypatch)
    processes = tasks.TaskProcesses()
    # EnergyPlus launches ReadVarsESO with cmd.exe, and besos launches EnergyPlus with cmd.exe on Windows
    system.add((10, 1000, 'energyplus.exe', 10), (11, 10, 'cmd.exe', 11), (12, 11, 'ReadVarsESO.exe', 12),
               (13, 11, 'conhost.exe', 12), (20, 1000, 'cmd.exe', 10), (21, 20, 'energyplus.exe', 11))
    # The programs that show a figure, and another shell, are not of the task
    system.add((30, 1000, 'viewer.exe', 10), (31, 30, 'python.exe', 11), (40, 1000, 'cmd.exe', 10))

    # All of them are found before any is ended
    assert sorted(process.pid for process in processes.find()) == [10, 11, 12, 13, 20, 21] and not system.ended
    assert processes.end()

    assert sorted(system.ended) == [10, 11, 12, 13, 20, 21] and sorted(system.table) == [30, 31, 40, 1000]
    # Each one before those that it could launch
    assert system.ended.index(10) < system.ended.index(11) < system.ended.index(12)


def test_only_the_processes_that_the_task_launches_are_ended(monkeypatch):
    from accim.gui import tasks

    # Another program, whose launcher had the number 300 and has ended; and a child of the window of before the task
    system = _FakeSystem(monkeypatch, (500, 300, 'python.exe', -50), (501, 500, 'energyplus.exe', -40),
                         (600, 1000, 'python.exe', 5))
    processes = tasks.TaskProcesses()
    # EnergyPlus gets the number 300; the child of before launches another process; one says nothing of its creation;
    # and one of another program has the number of the window as its parent, from before the window
    system.add((300, 1000, 'energyplus.exe', 10), (601, 600, 'python.exe', 11), (700, 1000, 'python.exe', None),
               (701, 300, 'python.exe', None), (800, 1000, 'python.exe', -5))

    assert processes.end()

    assert system.ended == [300]


def test_the_processes_launched_while_the_task_is_ended_are_found(monkeypatch):
    from accim.gui import tasks

    system = _FakeSystem(monkeypatch)
    processes = tasks.TaskProcesses()
    system.add(10, 1000, 'python.exe', 10)

    def launch():
        # The worker launches EnergyPlus just before it ends
        system.add(11, 10, 'energyplus.exe', time.time() - system.start)

    system.when_ended[10] = launch
    assert processes.end() and system.ended == [10, 11]

    # Another program gets the number of the worker later, and launches others: they are not of the task, also when
    # that program has ended
    later = time.time() - system.start + 60
    system.add((10, 1, 'python.exe', later), (12, 10, 'energyplus.exe', later + 1))
    assert processes.end() and system.ended == [10, 11]
    del system.table[10]
    assert processes.end() and system.ended == [10, 11]


def test_the_processes_that_cannot_be_ended_do_not_block_the_window(monkeypatch):
    from accim.gui import tasks

    system = _FakeSystem(monkeypatch)
    processes = tasks.TaskProcesses()
    system.add(10, 1000, 'energyplus.exe', 10)
    monkeypatch.setattr(tasks, '_end_process', lambda process: None)

    assert processes.end(seconds=0.3) is False


def test_the_window_goes_on_if_its_first_folder_is_gone(app, tmp_path, monkeypatch):
    start, work = tmp_path / 'start', tmp_path / 'work'
    start.mkdir()
    work.mkdir()
    monkeypatch.chdir(start)
    app.busy = True

    app.execute('Task', str(work), lambda: shutil.rmtree(start))
    app.process_messages()

    assert not app.busy and not app.errors and 'Task: done' in app.log.get('1.0', 'end')
    assert f'cannot go back to the folder {start}' in app.log.get('1.0', 'end')
    results = []
    app.execute('Another task', str(work), lambda: 2, on_done=results.append)
    app.process_messages()
    assert results == [2] and not app.errors


def test_a_task_that_does_not_stop_gives_python_back(closing_app, tmp_path, monkeypatch):
    import sys

    import accim.gui.app as app_module

    monkeypatch.setattr(app_module, 'STOP_SECONDS', 0.3)
    app = closing_app
    app.answers = [True]
    outside = os.getcwd(), sys.stdout, sys.stderr, builtins.input
    began = []
    # Nothing interrupts a sleep of a thread
    assert app.run_task('Long read', str(tmp_path), lambda: began.append(1) or time.sleep(3))
    assert _wait_for(lambda: began) and sys.stdout is not outside[1]

    assert app.close() is True

    assert app.task_running() and app.thread_name == 'accim: Long read'
    assert (os.getcwd(), sys.stdout, sys.stderr, builtins.input) == outside
    app._thread.join(20)
    assert not app.task_running() and (os.getcwd(), sys.stdout, sys.stderr, builtins.input) == outside


@pytest.fixture
def exits(monkeypatch):
    """The exit codes of the forced exits, without ending the tests."""
    app_module = pytest.importorskip('accim.gui.app')
    codes = []
    monkeypatch.setattr(app_module, 'os', SimpleNamespace(**{**vars(os), '_exit': codes.append}))
    monkeypatch.setattr(app_module, '_set_dpi_awareness', lambda: None)
    return codes


def _fake_window(monkeypatch, running):
    import accim.gui.app as app_module

    root = SimpleNamespace(protocol=lambda name, function: None, mainloop=lambda: None)
    monkeypatch.setattr(app_module, 'AccimApp', lambda: SimpleNamespace(
        root=root, close=None, task_running=lambda: running, thread_name='accim: Long read'))


def test_the_programs_that_open_the_window_go_on_when_it_is_closed(monkeypatch, exits):
    import sys
    import warnings

    import accim.gui

    monkeypatch.setattr(sys, 'argv', ['my_script.py'])
    _fake_window(monkeypatch, running=True)
    with pytest.warns(RuntimeWarning, match="the thread 'accim: Long read' is still running"):
        accim.gui.main()
    assert exits == []
    _fake_window(monkeypatch, running=False)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        accim.gui.main()
    assert exits == []


@pytest.mark.parametrize('command', ['accim-gui', 'C:/venv/Scripts/accim-gui.exe', 'accim-gui-script.py'])
def test_the_command_of_the_window_ends_with_it(monkeypatch, exits, command):
    import runpy
    import sys

    import accim.gui

    monkeypatch.setattr(sys, 'argv', [command])
    _fake_window(monkeypatch, running=False)
    accim.gui.main()
    assert exits == []
    _fake_window(monkeypatch, running=True)
    # The forced exit of the test returns
    with pytest.warns(RuntimeWarning):
        accim.gui.main()
    assert exits == [0]
    # python -m accim.gui
    monkeypatch.setattr(sys, 'argv', ['__main__.py'])
    with pytest.warns(RuntimeWarning):
        runpy.run_module('accim.gui', run_name='__main__')
    assert exits == [0, 0]


def test_closing_the_window_answers_the_question_of_the_task(closing_app, tmp_path):
    app = closing_app
    app.answers = [True]
    received = []

    assert app.run_task('Add the ACCIS', str(tmp_path),
                        lambda: received.append(app.ask_from_task('Add the ACCIS', 'Write the output IDFs?')))
    time.sleep(0.3)

    assert app.close() is True and not app.task_running()
    # It never gets a yes
    assert received in ([], [False])


def test_a_task_gets_the_answers_that_the_interface_knows_and_stops_at_the_other_questions(app, tmp_path):
    answers = {'Do you want to rename the rows?': 'n',
               'Column names will be the subplot titles. Do you want to rename them?': lambda question, printed: 'n'}

    def task():
        print('answers', [input('\nDo you want to rename the rows? [y/n]: '),
                          input('Column names will be the subplot titles. Do you want to rename them? [y/n]: ')])
        input('Please enter the city or subcountry: ')

    app.execute('A task', str(tmp_path), task, answers=answers)
    app.process_messages()
    assert "answers ['n', 'n']" in app.log.get('1.0', 'end')
    assert 'Please enter the city or subcountry' in app.errors[-1]


def test_the_tab_of_table(app, tmp_path, monkeypatch):
    (tmp_path / 'model.idf').write_text('')
    (tmp_path / 'model[CS_INT EN16798[CA_3[Seville.csv').write_text('')
    app.folder.set(str(tmp_path))
    tab = app.table

    assert tab.vars['idf_path'].get() == 'model.idf' and tab.summary.get().startswith('1 CSV files')
    assert forms.table_arguments(tab.form())['table']['datasets'] == ['model[CS_INT EN16798[CA_3[Seville.csv']
    assert tab.make_figure() is False and app.errors[-1] == 'Make the table first.'
    table = SimpleNamespace(
        df=pd.DataFrame({'ComfMod': ['CM_0', 'CM_3'], 'EPW': ['A', 'A'], 'Cooling (kWh/m2)': [1.0, 2.0],
                         'RMOT (C)': [10.0, 20.0]}),
        cols_for_multiindex=['ComfMod', 'EPW'], val_cols=['Cooling (kWh/m2)', 'RMOT (C)'],
        suggested_vars_dict={'ComfMod': ['CM_0', 'CM_3']})
    tab.show_table(table)
    assert len(tab.tree.get_children()) == 2 and 'ComfMod: CM_0, CM_3' in tab.summary.get()
    tab.rows_list.selection_set(0)
    tab.cols_list.selection_set(1)
    tab.y_list.selection_set(0)
    kwargs = forms.figure_arguments(tab.form())['kwargs']
    assert (kwargs['vars_to_gather_rows'], kwargs['vars_to_gather_cols']) == (['ComfMod'], ['EPW'])
    assert kwargs['data_on_x_axis'] == 'Cooling (kWh/m2)'
    assert kwargs['data_on_y_main_axis'] == [['Value', ['Cooling (kWh/m2)']]]
    # The figures ask nothing: the interface has no answers for them
    captured = {}
    monkeypatch.setattr(app, 'run_task', lambda title, folder, function, on_done=None, answers=None:
                        captured.update(answers=answers) or True)
    assert tab.make_figure() and captured['answers'] is None
    tab.vars['figure_type'].set('time')
    assert tab.x_combo.instate(['disabled'])
    # The long-term discomfort indicators of a table are shown in the log
    tab.vars['long_term_indicators'].set(True)
    tab.vars['frequency'].set('hourly')
    assert forms.table_arguments(tab.form())['table']['long_term_indicators'] is True
    logged = []
    monkeypatch.setattr(app, 'log_text', logged.append)
    table.long_term_indicators = pd.DataFrame({'Source': ['model[Seville'], 'Building_Occupied Hours (h)': [10.0]})
    tab.show_table(table)
    assert 'long-term discomfort indicators of CEN/TR 16798-2' in logged[-1]
    assert 'Building_Occupied Hours (h)' in logged[-1] and 'model[Seville' in logged[-1]
    # And those of the adaptation to the indoor climate (block F)
    tab.vars['indoor_adaptation_indicators'].set(True)
    assert forms.table_arguments(tab.form())['table']['indoor_adaptation_indicators'] is True
    table.indoor_adaptation_indicators = pd.DataFrame({'Source': ['model[Seville'],
                                                       'Building_Overcooling Hours (h)': [3.0]})
    tab.show_table(table)
    assert 'adaptation to the indoor climate (block F)' in logged[-1]
    assert 'Building_Overcooling Hours (h)' in logged[-1] and 'model[Seville' in logged[-1]


def test_the_tab_of_the_parametric_study(app, tmp_path):
    for name in ('model.idf', 'a.epw'):
        (tmp_path / name).write_text('')
    app.folder.set(str(tmp_path))
    tab = app.parametric

    assert tab.samples_entry.instate(['disabled'])
    assert all(widget.instate(['disabled']) for widget in tab.existing_hvac_widgets)
    tab.vars['script_type'].set('ex_ac')
    assert not any(widget.instate(['disabled']) for widget in tab.existing_hvac_widgets)
    assert str(tab.availability_combo.cget('state')) == 'normal'
    tab.vars['existing_hvac_radiant_setpoints'].set(False)
    assert forms.parametric_arguments(dict(tab.form(), parameters=[('category', '1')]))['existing_hvac'][
        'existing_hvac_radiant_setpoints'] is False
    tab.vars['script_type'].set('vrf_mm')
    tab.parameter_name.set('comfort_standard')
    tab.parameter_values.set('1, 2')
    assert tab.set_parameter()
    tab.parameter_values.set('1 to 2')
    assert tab.set_parameter() and tab.parameter_rows() == [('comfort_standard', '1 to 2')]
    assert tab.run() is False and 'the full set needs options' in app.errors[-1]
    tab.parameter_values.set('one')
    assert not tab.set_parameter() and "'one' is not a number" in app.errors[-1]
    tab.vars['parameters_type'].set('accim custom model')
    assert tab.parameter_name.get() == forms.CUSTOM_MODEL_PARAMETERS[0]
    tab.vars['sampling'].set('lhs')
    assert not tab.samples_entry.instate(['disabled'])
    form = tab.form()
    assert (form['idf'], form['epws']) == ('model.idf', ['a.epw'])
    with pytest.raises(FormError, match="'comfort_standard' is not a parameter of the accim custom model"):
        forms.parametric_arguments(form)
    tab.show_results(pd.DataFrame({'custom_slope': [0.3, 0.4], 'Heating:Electricity': [1.0, 2.0]}))
    assert len(tab.tree.get_children()) == 2 and tab.count.get().startswith('2 simulations')


def test_the_setpoints_of_the_hooks_in_the_tab_of_the_parametric_study(app, tmp_path, monkeypatch):
    for name in ('model.idf', 'a.epw'):
        (tmp_path / name).write_text('')
    app.folder.set(str(tmp_path))
    _synchronous(app)
    tab = app.parametric

    def enabled():
        return {name for name, widget in tab.hook_fields.items() if not widget.instate(['disabled'])}

    # The tab opens with the predefined models: the fields of the setpoints of a hook are disabled
    assert set(tab.hook_fields) == set(forms.HOOK_SETPOINT_FIELDS) | set(forms.HOOK_SETPOINT_OPTIONS)
    assert enabled() == set()
    assert tab.hook_note.cget('text') == ('Only with the parameters types of the setpoints of a hook: set setpoints, '
                                          'sun2026 setpoints, athb setpoints, pmv hook setpoints.')
    # With each of their parameters types: its parameters, and the fields of its function with their defaults
    for parameters_type, setpoints in forms.PARAMETRIC_HOOK_SETPOINTS.items():
        tab.vars['parameters_type'].set(parameters_type)
        assert enabled() == set(forms.HOOK_SETPOINT_PARAMETERS[setpoints]), parameters_type
        assert list(tab.parameter_combo.cget('values')) == list(forms.PARAMETERS_TYPES[parameters_type])
        assert tab.parameter_name.get() == forms.PARAMETERS_TYPES[parameters_type][0]
        assert tab.hook_note.cget('text').startswith(f'{forms.HOOK_SETPOINT_FUNCTIONS[setpoints]}: ')
    assert 'tolerance_k 0.05' in tab.hook_note.cget('text')
    tab.vars['parameters_type'].set('accim custom model')
    assert enabled() == set() and tab.parameter_name.get() == forms.CUSTOM_MODEL_PARAMETERS[0]
    # Comfort standard 24 in comfort mode 2 with the fallback of the EMS, and its offset as the parameter
    tab.vars['parameters_type'].set('sun2026 setpoints')
    assert 'apply_sun2026_setpoints: the causal SET band' in tab.hook_note.cget('text')
    assert 'comfort_mode 1, category 80, tr_mode zone' in tab.hook_note.cget('text')
    tab.vars['script_type'].set('vrf_ac')
    tab.vars['comfort_mode'].set('2')
    tab.vars['set_offset'].set('2')
    tab.vars['ems_fallback'].set(True)
    # The fields of the other functions are disabled, and what they have is left out
    tab.vars['cooling_setpoint'].set('27')
    tab.parameter_name.set('set_offset')
    tab.parameter_values.set('1, 2, 3')
    assert tab.set_parameter()
    arguments = forms.parametric_arguments(tab.form())
    assert arguments['setpoints_arguments'] == dict(comfort_mode=2, set_offset=2, ems_fallback=True)
    assert arguments['accis_params_dict'] == {'set_offset': [1, 2, 3]}
    # A wrong value of a field is shown, and nothing runs
    tab.vars['ems_slope'].set('steep')
    assert tab.run() is False and app.errors[-1] == "ems_slope: 'steep' is not a number."
    tab.vars['ems_slope'].set('')
    # The question before the simulations, with those that the plan can have; without a yes, nothing runs
    asked = []
    app.ask_yes_no = lambda title, message: asked.append(message) or False
    assert tab.run() is False and asked == ['Run up to 3 simulations, with the results in gui_parametric_results?']
    assert tab.count.get().startswith('At most 3 simulations (the combinations whose heating setpoint is not lower '
                                      'than the cooling one are left out)')
    # With a yes, the task gets the arguments of the form
    from accim.gui import tasks

    studies = []
    monkeypatch.setattr(tasks, 'parametric_study',
                        lambda study: studies.append(study) or pd.DataFrame({'set_offset': [1.0, 2.0, 3.0]}))
    app.ask_yes_no = lambda title, message: True
    assert tab.run() is True
    assert studies == [arguments] and len(tab.tree.get_children()) == 3
    # The values of the fields in the sessions
    state = tab.state()
    assert (state['parameters_type'], state['comfort_mode'], state['set_offset'], state['ems_fallback']) == (
        'sun2026 setpoints', '2', '2', True)
    assert state['parameters'] == [('set_offset', '1, 2, 3')]
    tab.vars['parameters_type'].set('accim predefined model')
    tab.vars['set_offset'].set('')
    tab.vars['ems_fallback'].set(False)
    assert tab.restore(state) == []
    assert tab.state() == state and enabled() == set(forms.HOOK_SETPOINT_PARAMETERS['sun2026'])
    # A session of before, without these fields, leaves them as they are
    old = {name: value for name, value in state.items()
           if name not in forms.HOOK_SETPOINT_FIELDS and name not in forms.HOOK_SETPOINT_OPTIONS}
    old['parameters_type'] = 'accim predefined model'
    assert tab.restore(old) == [] and tab.vars['set_offset'].get() == '2' and enabled() == set()

# Sessions ------------------------------------------------------------------------------------------------------------

def _synchronous(app):
    """Run the tasks of the window at once, in the thread of the test (they run in another thread otherwise)."""
    def run_task(title, folder, function, on_done=None, answers=None):
        app.execute(title, folder, function, on_done, answers)
        app.process_messages()
        return True

    app.run_task = run_task


def _hours_summary(folder):
    """The hours within the setpoints of two simulations: 100 % and 50 % of their occupied hours."""
    folder.mkdir()
    for name, within in (('a.csv', [1.0, 1.0]), ('b.csv', [1.0, 0.0])):
        pd.DataFrame({'Date/Time': ['01/01 01:00:00', '01/01 02:00:00'],
                      'EMS:Occupied Hours_ZONE1 [H](Hourly)': [1.0, 1.0],
                      'EMS:Occupied Comfortable Hours_No Applicability_ZONE1 [H](Hourly)': within}).to_csv(
            folder / name, index=False)
    from accim.data.postprocessing.setpoint_hours import hours_within_setpoints

    return hours_within_setpoints(str(folder))


def test_the_menu_of_the_sessions(app):
    assert app.menu.entrycget(0, 'label') == 'Session'
    sessions = app.root.nametowidget(app.menu.entrycget(0, 'menu'))
    assert [sessions.entrycget(index, 'label') for index in range(2)] == ['Open a session...', 'Save the session...']


def test_a_session_of_the_window_is_saved_and_opened_again(app, tmp_path, monkeypatch):
    import accim.gui.app as app_module

    folder = tmp_path / 'work'
    folder.mkdir()
    for name in ('model.idf', 'other.idf', 'a.epw', 'b.epw'):
        (folder / name).write_text('')
    app.folder.set(str(folder))
    _synchronous(app)
    add, rename, hours, table_tab, parametric = app.add_accis, app.rename_epws, app.hours, app.table, app.parametric
    # Values in the forms of all the tabs, and results in three of them
    add.idf_list.selection_clear(0, 'end')
    add.idf_list.selection_set(1)
    add.vars['script_type'].set('ex_mm')
    add.vars['category'].set('1 2')
    add.vars['existing_hvac_ideal_loads_backup'].set(True)
    add.frequencies['daily'].set(True)
    add.hvac_modes[0].set(True)
    add.standard_list.selection_set(2)
    add.zone_name.set('Block1:Zone2')
    add.zone_text.set('comfort_standard=2, category=80')
    assert add.set_zone()
    app.apmv.vars['output_idf'].set('model_aPMV_2.idf')
    app.apmv.frequencies['monthly'].set(True)
    app.apmv.zone_table.zone.set('Block1:Zone1')
    app.apmv.zone_table.vars['pmv_cooling_setpoint'].set('0.7')
    assert app.apmv.zone_table.set_zone()
    app.hook_setpoints.vars['setpoints'].set('sun2026')
    app.hook_setpoints.vars['tsv_limit'].set('0.7')
    app.hook_setpoints.frequencies['timestep'].set(True)
    rename.epw_list.selection_clear(0, 'end')
    rename.epw_list.selection_set(1)
    rename.cities.insert('1.0', 'b = Sevilla')
    rename.delete_originals.set(True)
    app.run.vars['processes'].set('3')
    app.run.vars['only_accim_idfs'].set(False)
    hours.zones.set('all')
    hours.show(_hours_summary(tmp_path / 'hours'), 75)
    table = SimpleNamespace(
        df=pd.DataFrame({'ComfMod': ['CM_0', 'CM_3'], 'EPW': ['A', 'B'], 'Cooling (kWh/m2)': [1.0, 2.0],
                         'RMOT (C)': [10.0, 20.0]}),
        cols_for_multiindex=['ComfMod', 'EPW'], val_cols=['Cooling (kWh/m2)', 'RMOT (C)'],
        suggested_vars_dict={'ComfMod': ['CM_0', 'CM_3'], 'EPW': ['A', 'B']}, frequency='runperiod')
    table_tab.show_table(table)
    table_tab.rows_list.selection_set(0)
    table_tab.cols_list.selection_set(1)
    table_tab.y_list.selection_set(0, 1)
    table_tab.vars['data_on_x_axis'].set('RMOT (C)')
    table_tab.vars['figname'].set('my_figure')
    table_tab.levels['block'].set(True)
    parametric.vars['parameters_type'].set('accim custom model')
    parametric.vars['sampling'].set('lhs')
    parametric.parameter_name.set('custom_slope')
    parametric.parameter_values.set('0.2 to 0.6')
    assert parametric.set_parameter()
    parametric.epw_list.selection_clear(0, 'end')
    parametric.epw_list.selection_set(1)
    parametric.show_results(pd.DataFrame({'custom_slope': [0.3, 0.4], 'Heating:Electricity': [1.0, 2.0]}))
    saved = {key: tab.state() for key, tab in app.tabs().items()}

    monkeypatch.setattr(app_module.filedialog, 'asksaveasfilename', lambda **kwargs: str(tmp_path / 'session.pkl'))
    assert app.save_session()

    assert 'The session has been saved in' in app.log.get('1.0', 'end') and not app.errors
    readable = json.loads((tmp_path / 'session.json').read_text(encoding='utf-8'))['objects']
    assert sorted(readable) == ['gui_forms', 'hours_within_setpoints', 'parametric_results', 'table']
    forms_json = readable['gui_forms']['value']
    assert forms_json['folder'] == str(folder) and forms_json['run']['processes'] == '3'
    assert forms_json['add_accis']['zone_arguments'] == [['Block1:Zone2', 'comfort_standard=2, category=80']]
    assert forms_json['apmv']['zone_setpoints'] == [['Block1:Zone1', 'pmv_cooling_setpoint=0.7']]
    assert forms_json['hook_setpoints']['setpoints'] == 'sun2026'
    assert forms_json['hook_setpoints']['output_frequencies'] == ['timestep']
    assert readable['parametric_results']['value']['data'] == {'custom_slope': [0.3, 0.4],
                                                               'Heating:Electricity': [1.0, 2.0]}

    # Another session: other values, another folder and no results; and an EPW is no longer in the folder
    add.vars['script_type'].set('vrf_ac')
    add.zone_tree.delete(*add.zone_tree.get_children())
    app.apmv.zone_table.set_rows([])
    app.hook_setpoints.vars['setpoints'].set('athb')
    app.hook_setpoints.vars['tsv_limit'].set('')
    app.hook_setpoints.frequencies['timestep'].set(False)
    rename.cities.delete('1.0', 'end')
    app.run.vars['processes'].set('1')
    hours.clear()
    table_tab.clear()
    parametric.clear_results()
    (folder / 'b.epw').unlink()
    (tmp_path / 'other').mkdir()
    app.folder.set(str(tmp_path / 'other'))
    monkeypatch.setattr(app_module.filedialog, 'askopenfilename', lambda **kwargs: str(tmp_path / 'session.pkl'))

    assert app.open_session()

    assert app.folder.get() == str(folder) and not app.errors
    expected = copy.deepcopy(saved)
    expected['rename_epws']['epws'] = expected['parametric']['epws'] = []
    assert {key: tab.state() for key, tab in app.tabs().items()} == expected
    log = app.log.get('1.0', 'end')
    assert 'EPWs of "4. Rename the EPWs": b.epw not found.' in log
    assert 'EPWs of "8. Parametric study": b.epw not found.' in log
    # The fields of the function of the setpoints of the session are those enabled
    assert not app.hook_setpoints.fields['tsv_limit'].instate(['disabled'])
    assert app.hook_setpoints.fields['met'].instate(['disabled'])
    assert hours.result.get().startswith('1 of the 2 simulations reach 75') and not hours.export_button.instate(
        ['disabled'])
    assert table_tab.table is not None and len(table_tab.tree.get_children()) == 2
    assert not table_tab.figure_button.instate(['disabled'])
    assert parametric.results is not None and len(parametric.tree.get_children()) == 2


def test_a_session_without_results_clears_those_of_the_window(app, tmp_path):
    from accim.gui import tasks
    from accim.utils import save_session

    _synchronous(app)
    app.parametric.show_results(pd.DataFrame({'custom_slope': [0.3]}))
    app.table.show_table(SimpleNamespace(df=pd.DataFrame({'ComfMod': ['CM_0'], 'Cooling': [1.0]}),
                                         cols_for_multiindex=['ComfMod'], val_cols=['Cooling'],
                                         suggested_vars_dict={}))
    save_session(tmp_path / 'empty', **{tasks.SESSION_FORMS: {'folder': str(tmp_path / 'missing')}})

    assert app.open_session(str(tmp_path / 'empty.pkl'))

    assert app.parametric.results is None and not app.parametric.tree.get_children()
    assert app.table.table is None and app.table.save_button.instate(['disabled'])
    assert f'The working folder of the session, {tmp_path / "missing"}, does not exist' in app.log.get('1.0', 'end')
    # The sessions saved in Python are not those of the window
    save_session(tmp_path / 'python', csvs=['a.csv'])
    assert app.open_session(str(tmp_path / 'python.pkl')) and 'not by the interface' in app.errors[-1]


def test_the_fields_that_a_session_does_not_have_get_their_defaults(app, tmp_path):
    from accim.gui import tasks

    for name in ('a.idf', 'b.idf'):
        (tmp_path / name).write_text('')
    app.folder.set(str(tmp_path))
    app.table.vars['level_excluded_zones'].set('Zone1')
    session = copy.deepcopy(app.session_objects())
    state = session[tasks.SESSION_FORMS]
    # A session of before these fields, and of before a tab
    for name in ('block_zone_hierarchy', 'halved_floor_areas', 'sizing_periods'):
        del state['table'][name]
    for name in ('output_dir', 'overwrite'):
        del state['rename_epws'][name]
    del state['hook_setpoints'], state['add_accis']['idfs']
    table, rename = app.table.vars, app.rename_epws.vars
    table['sizing_periods'].set(True)
    table['halved_floor_areas'].set(list(forms.HALVED_FLOOR_AREAS)[1])
    table['block_zone_hierarchy'].set('Block1 = Zone1')
    table['level_excluded_zones'].set('')
    rename['overwrite'].set(True)
    rename['output_dir'].set('other')
    app.hook_setpoints.vars['met'].set('1.4')
    app.hook_setpoints.frequencies['daily'].set(True)
    _select_only(app.add_accis.idf_list, ['b.idf'])

    app.restore_session(session)

    for variables, defaults in ((table, forms.TABLE_DEFAULTS), (rename, forms.RENAME_EPWS_DEFAULTS)):
        for name in {'block_zone_hierarchy', 'halved_floor_areas', 'sizing_periods', 'output_dir',
                     'overwrite'} & set(variables):
            assert variables[name].get() == defaults[name]
    assert table['level_excluded_zones'].get() == 'Zone1'
    assert app.hook_setpoints.vars['met'].get() == '' and not app.hook_setpoints.frequencies['daily'].get()
    # The files are those of the folder: they have no defaults
    assert app.add_accis.form()['idfs'] == ['b.idf']
    log = app.log.get('1.0', 'end')
    assert ('these fields of "7. Table and figures", which get their defaults: block_zone_hierarchy, '
            'halved_floor_areas, sizing_periods.') in log
    assert 'these fields of "4. Rename the EPWs", which get their defaults: output_dir, overwrite.' in log
    assert 'does not have the fields of "3. Setpoints of a hook"' in log and log.count('defaults') == 3


def test_the_tab_of_table_saves_and_opens_tables(app, tmp_path, monkeypatch):
    import accim.gui.app as app_module
    from .test_table_methods import SAMPLE_CSVS, _sample_table

    if len(SAMPLE_CSVS) != 4:
        pytest.skip('needs the sample CSV files of the repository')
    for csv in SAMPLE_CSVS:
        shutil.copy(csv, tmp_path)
    table = _sample_table(tmp_path)
    table.format_table(type_of_table='custom', custom_cols=['Building_Total_Cooling Energy Demand'])
    table.save(tmp_path / 'python_table')
    app.folder.set(str(tmp_path))
    _synchronous(app)
    tab = app.table

    assert tab.save_table() is False and app.errors[-1] == 'Make the table first.'
    # A table saved in Python, with the columns that it had
    monkeypatch.setattr(app_module.filedialog, 'askopenfilename', lambda **kwargs: str(tmp_path / 'python_table.pkl'))
    assert tab.open_table()
    opened = tab.table
    assert opened.type_of_table == 'custom' and list(opened.df.columns) == opened.indexcols + opened.val_cols
    assert tab.summary.get().startswith(f'Table of {tmp_path / "python_table.pkl"} (runperiod): 4 rows')
    assert len(tab.tree.get_children()) == 4 and not tab.save_button.instate(['disabled'])
    # Saved by the tab, with its JSON file
    monkeypatch.setattr(app_module.filedialog, 'asksaveasfilename', lambda **kwargs: str(tmp_path / 'gui_table.pkl'))
    assert tab.save_table()
    assert json.loads((tmp_path / 'gui_table.json').read_text(encoding='utf-8'))['type_of_table'] == 'custom'
    tab.clear()
    assert tab.table is None and tab.save_button.instate(['disabled']) and tab.summary.get().startswith('4 CSV')
    assert tab.open_table(str(tmp_path / 'gui_table.pkl'))
    pd.testing.assert_frame_equal(tab.table.df, opened.df)
    # Other files are not tables
    pd.to_pickle(pd.DataFrame(), tmp_path / 'frame.pkl')
    assert tab.open_table(str(tmp_path / 'frame.pkl')) and 'does not have a table saved with Table.save' in \
        app.errors[-1]
    assert tab.table is not None


def test_the_files_of_the_window_can_have_relative_paths(app, tmp_path, monkeypatch):
    from accim.gui import tasks

    # The tasks run in the folder of the file: the relative paths are made absolute before
    (tmp_path / 'sub').mkdir()
    monkeypatch.chdir(tmp_path)
    _synchronous(app)
    app.run.vars['processes'].set('5')

    assert app.save_session(os.path.join('sub', 'session.pkl'))
    app.run.vars['processes'].set('1')
    assert app.open_session(os.path.join('sub', 'session.pkl'))

    assert not app.errors and (tmp_path / 'sub' / 'session.json').is_file()
    assert app.run.vars['processes'].get() == '5' and Path(os.getcwd()) == tmp_path
    paths = []
    table = SimpleNamespace(df=pd.DataFrame({'ComfMod': ['CM_0'], 'Cooling': [1.0]}), cols_for_multiindex=['ComfMod'],
                            val_cols=['Cooling'], suggested_vars_dict={},
                            save=lambda path: paths.append(path) or (path, path))
    app.table.show_table(table)
    monkeypatch.setattr(tasks, 'open_table', lambda path: paths.append(path) or table)
    assert app.table.save_table(os.path.join('sub', 'table.pkl'))
    assert app.table.open_table(os.path.join('sub', 'table.pkl'))
    assert paths == [str(tmp_path / 'sub' / 'table.pkl')] * 2 and not app.errors
