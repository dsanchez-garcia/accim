# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""Tests of what the comparison of the graphical interface with the functions of accim found on 2026-12-29: arguments
that it could not give or left out without a word, values that it turned into others, and ends of a task that it did
not tell."""
import os
import threading

import pytest

from accim.gui import forms
from accim.gui.forms import FormError

from . import test_gui
from .test_gui import _form, _parametric_form, _synchronous

#: The hidden window of the tests of the interface
app = test_gui.app

#: The arguments of a zone with the custom model and without its coefficients
CUSTOM_ZONE = ('Zone1', 'comfort_standard=99, category=80, comfort_mode=3')


def _add_accis_arguments(folder, **values):
    arguments = forms.add_accis_arguments(_form(folder, **values))
    forms.check_output_idfs(arguments)
    return arguments


def test_the_arguments_of_a_zone_that_are_names():
    from accim.sim.ems.drift_limiter import check_drift_arguments
    from accim.sim.ems.mixed_mode_control import check_control

    # The names were not numbers for the form, and AddAccis refused the codes of drift_mode, which the form took
    assert forms.parse_zone_arguments('mixed_mode_control=rule, drift_mode=Rate') == {'mixed_mode_control': 'rule',
                                                                                      'drift_mode': 'rate'}
    # The codes, in the session files saved with them
    assert forms.parse_zone_arguments('mixed_mode_control=0; drift_mode=2') == {'mixed_mode_control': 'default',
                                                                               'drift_mode': 'window'}
    for name, check in (('drift_mode', check_drift_arguments), ('mixed_mode_control', check_control)):
        values = list(forms._codes(name))
        for value in values:
            check(forms.parse_zone_arguments(f'{name}={value}')[name])
        with pytest.raises(FormError, match=rf"{name}: 'other' is not one of its values \({', '.join(values)}\)"):
            forms.parse_zone_arguments(f'{name}=other')
    with pytest.raises(FormError):
        forms.parse_zone_arguments('setpoint_tolerance=0,25')
    # The text of a row of the table is read again as it is
    assert forms.zone_row_text({}, 'drift_mode=1, mixed_mode_control=1') == 'drift_mode=rate, mixed_mode_control=rule'


def test_a_zone_takes_the_custom_model_and_the_weather_file_of_the_form(tmp_path):
    (tmp_path / 'Seville.epw').write_text('')
    values = dict(custom_slope='0.4', custom_regimes='cooling_season: 0.33 18.8 2 -3 10 30 10 30', epw='Seville.epw')
    # Neither without zones, nor with those of comfort standards that do not use them
    for zones in ([], [('Zone1', 'comfort_standard=2, category=80')]):
        arguments = _add_accis_arguments(tmp_path, zone_arguments=zones, **values)
        assert not {'custom_slope', 'custom_regimes', 'custom_outdoor_metric', 'epw'} & set(arguments)
    # A zone with the custom model got coefficients of 0, so setpoints of 0 °C, while the EMS code that the window
    # showed for it had those of the form
    arguments = _add_accis_arguments(tmp_path, zone_arguments=[CUSTOM_ZONE], **values)
    assert (arguments['custom_slope'], arguments['custom_intercept']) == (0.4, 17.8)
    assert set(forms.CUSTOM_MODEL_FIELDS) <= set(arguments) and arguments['custom_outdoor_metric'] == 'pmot'
    assert len(arguments['custom_regimes']) == 1 and arguments['epw'] == str(tmp_path / 'Seville.epw')
    _, shown = forms.setpoint_ems_code_calls(_form(tmp_path, zone_arguments=[CUSTOM_ZONE], **values))[-1]
    for name in (*forms.CUSTOM_MODEL_FIELDS, 'custom_outdoor_metric', 'custom_regimes', 'epw'):
        assert shown[name] == arguments[name]
    # The weather file, with the other comfort standards whose outdoor metric begins with it
    for number in forms.weather_file_standards(forms.COMFORT_STANDARDS):
        standard = forms.COMFORT_STANDARDS[number]
        zone = ('Zone1', f'comfort_standard={number}, category={next(iter(standard.categories))}, '
                         f'comfort_mode={next(iter(standard.comfort_modes))}')
        assert _add_accis_arguments(tmp_path, zone_arguments=[zone], **values)['epw'] == str(tmp_path / 'Seville.epw')


def test_the_fields_of_the_custom_model_follow_the_zones(app):
    tab = app.add_accis
    disabled = lambda: (tab.custom_widgets[0].instate(['disabled']), tab.epw_entry.instate(['disabled']))  # noqa: E731
    assert disabled() == (True, True)
    tab.zone_name.set('Zone1')
    for text, expected in ((CUSTOM_ZONE[1], (False, False)), ('comfort_standard=3, category=80', (True, False)),
                           ('comfort_standard=2, category=80', (True, True)), (CUSTOM_ZONE[1], (False, False))):
        tab.zone_table.clear_fields()
        tab.zone_text.set(text)
        assert tab.set_zone() and disabled() == expected
    # They are those of the form with the setpoints based on the PMV, which do not use the custom model
    tab.vars['setpoint_type'].set('pmv')
    assert disabled() == (True, True)
    tab.vars['setpoint_type'].set('temperature')
    tab.zone_tree.selection_set(tab.zone_tree.get_children())
    tab.remove_zones()
    assert disabled() == (True, True)


def test_a_zone_takes_the_numbers_of_the_limiter_of_the_form(tmp_path):
    zone = [('Zone1', 'drift_mode=rate, alpha_indoor=0.9')]
    arguments = _add_accis_arguments(tmp_path, max_drift_rate='0.3', zone_arguments=zone)
    assert arguments['max_drift_rate'] == 0.3 and 'drift_mode' not in arguments
    assert 'max_drift_rate' not in _add_accis_arguments(tmp_path, max_drift_rate='0.3')
    # The EMS code of the setpoints of the other zones does not have the limiter
    calls = forms.setpoint_ems_code_calls(_form(
        tmp_path, max_drift_rate='0.3', zone_arguments=[('Zone1', 'comfort_standard=1, category=2, drift_mode=rate')]))
    assert [(kwargs.get('drift_mode'), kwargs.get('max_drift_rate')) for _, kwargs in calls] == [(None, None),
                                                                                                ('rate', 0.3)]


@pytest.mark.parametrize('name', ['ventilation_setpoint_offset', 'min_outdoor_temp_offset', 'max_wind_speed',
                                  'report_hours_below'])
def test_a_decimal_comma_does_not_make_two_numbers(tmp_path, name):
    # '7,5' was 7 and 5: two output IDFs for each combination, without a word
    with pytest.raises(FormError, match=f'{name}: 7,5 can be one number or two: write 7.5, with a point, or 7 5, with'):
        forms.add_accis_arguments(_form(tmp_path, **{name: '9 7,5'}))
    for text in ('7.5, 5', '7.5 5', '7.5;5', '7.5,5'):
        assert forms.add_accis_arguments(_form(tmp_path, **{name: text}))[name] == [7.5, 5]
    assert forms.add_accis_arguments(_form(tmp_path, **{name: '1,2,3'}))[name] == [1, 2, 3]


def test_a_decimal_comma_in_the_comfort_modes(tmp_path):
    assert _add_accis_arguments(tmp_path, category='1,2', comfort_mode='1,3')['comfort_mode'] == [1, 3]
    values = dict(comfort_standard=[1, 14], category='1,2,80', comfort_mode='1,3')
    # 1.3 is a comfort mode of AUS DeDear
    for function in (forms.add_accis_arguments, forms.setpoint_ems_code_calls):
        with pytest.raises(FormError, match='comfort_mode: 1,3 can be one number or two'):
            function(_form(tmp_path, **values))
    assert _add_accis_arguments(tmp_path, **dict(values, comfort_mode='1, 3'))['comfort_mode'] == [1, 3]


def test_a_value_given_twice_counts_once(tmp_path):
    arguments = _add_accis_arguments(tmp_path, category='3 3', max_wind_speed='50 50.0')
    assert arguments['category'] == [3] and arguments['max_wind_speed'] == [50]
    assert forms.output_idf_count(arguments) == 1


@pytest.mark.parametrize('values, message', [
    (dict(opening_factor_max_temp_diff='1'), 'must be above opening_factor_min_temp_diff'),
    (dict(min_opening_factor='3'), 'min_opening_factor must be between 0 and 1, not 3'),
    (dict(drift_mode='window', delta_cool='0.05', delta_heat='0.05'), 'must be at least twice the tolerance'),
    (dict(drift_mode='window', delta_cool='', delta_heat='0.1', setpoint_tolerance_start='0.6',
          setpoint_tolerance_end='0.6'), r'\(1.1 K\) must be at least twice the tolerance'),
    (dict(heating_setpoint_minimum='20', cooling_setpoint_maximum='20.1'), 'must be at least twice the tolerance'),
    ('opening_factor_min_temp_diff=6', r"must be above opening_factor_min_temp_diff \(6\) \(zone 'Zone1'\)"),
    ('min_opening_factor=-0.1', r"min_opening_factor must be between 0 and 1 \(zone 'Zone1'\), not -0.1"),
    ('max_wind_speed=-3', r"max_wind_speed must be 0 or more \(zone 'Zone1'\), not -3"),
    ('drift_mode=window, delta_cool=0.2, delta_heat=0.2, setpoint_tolerance=0.25', r"tolerance .* \(zone 'Zone1'\)"),
    ('heating_setpoint_minimum=20, cooling_setpoint_maximum=20.4, setpoint_tolerance=0.25', r"tolerance .* 'Zone1'"),
])
def test_the_form_checks_what_accis_checks_after_preparing_the_models(tmp_path, values, message):
    zone = isinstance(values, str)
    with pytest.raises(FormError, match=message):
        _add_accis_arguments(tmp_path, script_type='vrf_mm',
                             **(dict(zone_arguments=[('Zone1', values)]) if zone else values))
    if 'opening' in str(values):
        # Full air-conditioning does not use the opening factor
        _add_accis_arguments(tmp_path, script_type='vrf_ac',
                             **(dict(zone_arguments=[('Zone1', values)]) if zone else values))


@pytest.mark.parametrize('suffix', ['a:b', 'a/b', 'a\\b', 'a[b', 'what?'])
def test_the_suffix_of_the_names_of_the_output_idfs(tmp_path, suffix):
    # Windows wrote the output IDF of 'a:b' in a stream of a file of 0 bytes, and the window said that it was written
    with pytest.raises(FormError, match='name_suffix: give it without'):
        forms.add_accis_arguments(_form(tmp_path, name_suffix=suffix))
    assert forms.add_accis_arguments(_form(tmp_path, name_suffix=' año 1_(b) '))['name_suffix'] == 'año 1_(b)'


def test_the_weather_file_of_a_relative_folder(tmp_path, monkeypatch):
    # AddAccis runs in the folder, where it did not find 'models/Seville.epw'
    (tmp_path / 'models').mkdir()
    (tmp_path / 'models' / 'Seville.epw').write_text('')
    monkeypatch.chdir(tmp_path)
    for folder, epw in (('models', 'Seville.epw'), (str(tmp_path / 'models'), 'Seville.epw'),
                        ('models', str(tmp_path / 'models' / 'Seville.epw'))):
        arguments = forms.add_accis_arguments(_form(folder, comfort_standard=[9], category='80', epw=epw))
        assert os.path.isabs(arguments['epw']) and arguments['epw'] == str(tmp_path / 'models' / 'Seville.epw')


def test_the_window_tells_the_input_idfs_that_accis_leaves_out(app, tmp_path, monkeypatch):
    from accim.sim import accis

    for name in ('a.idf', 'b.idf', 'b2.idf'):
        (tmp_path / name).write_text('')
    app.folder.set(str(tmp_path))
    _synchronous(app)
    taken, questions = ['a', 'b2'], []

    class FakeAddAccis:
        def __init__(self, idfs, **kwargs):
            names = [f'{name[:-4]}[CS_INT EN16798.idf' for name in idfs if name[:-4] in taken]
            print(f'And the total number of output IDFs is going to be {len(names)}')
            written = input('Do you still want to run ACCIS? [y/n]: ') == 'y'
            self.output_idfs = dict.fromkeys(names, 'path') if written else {}

    monkeypatch.setattr(accis, 'AddAccis', FakeAddAccis)
    app.ask_yes_no = lambda title, message: questions.append(message) or True
    # The warning of b.idf was only in the log
    assert app.add_accis.add()
    assert app.errors == ['2 output IDFs have been written. There are none of b.idf: the log says why.']
    # Without any output IDF, the window asked whether to write 0, and only the log said that there was none
    taken.clear()
    assert app.add_accis.add()
    assert app.errors[-1] == ('0 output IDFs have been written. There are none of a.idf, b.idf, b2.idf: the log says '
                              'why.')
    assert len(questions) == 1 and app.infos == []


def test_the_window_says_what_the_ventilation_controls_do_with_natural_ventilation(app):
    from accim.sim.ems.program_lines import SET_WINDOW_OPERATION

    # Their descriptions are those of HVAC mode 2: with HVAC mode 1, control 1 opens the windows above the cooling
    # setpoint without the tolerance, not above the heating one, and both controls with the opening factor
    lines = list(SET_WINDOW_OPERATION)
    assert 'if {window}_OpT > ACSTnoTol' in lines[lines.index('elseif VentCtrl == 1'):]
    mode_1 = lines.index('elseif HVACmode == 1')
    assert lines[mode_1 + 2] == 'set {window}_VentOpenFact = {window}_MyVOF'

    note = [text for text in _texts(app.add_accis.body) if 'HVAC mode 1' in text]
    assert note == [forms.VENTILATION_NOTE] and '1, above the upper comfort limit, both with the opening' in note[0]


def _texts(widget):
    """The texts of a widget and of those that it has."""
    return ([str(widget.cget('text'))] if 'text' in widget.keys() else []) + sum(
        (_texts(child) for child in widget.winfo_children()), [])


def test_the_window_says_what_the_thermostats_get_on_the_minimum_and_the_maximum(app):
    from accim.sim.ems.setpoint_limits import thermostat_limits

    # Until 2027-01-01 it said that they get the minimum and the maximum themselves, as until 2026-11-12
    assert thermostat_limits(20, 26, 0.1, -0.1) == (20.1, 25.9)
    [note] = [text for text in _texts(app.add_accis.body) if text.startswith('The heating setpoint is not lower')]
    assert 'the thermostats get the minimum plus the tolerance and the maximum minus it' in note


def test_a_task_that_cannot_start_does_not_leave_the_window_busy(app, tmp_path, monkeypatch):
    def start(thread):
        raise RuntimeError("can't start new thread")

    with monkeypatch.context() as patch:
        patch.setattr(threading.Thread, 'start', start)
        with pytest.raises(RuntimeError, match="can't start new thread"):
            app.run_task('A task', str(tmp_path), lambda: None)
    assert not app.busy and app.status.get() == 'A task: failed.' and not app.task_running()


def test_the_values_of_the_parametric_study_that_are_names(tmp_path):
    from accim.parametric_and_optimisation.funcs_for_besos.param_accis import _drift_mode_code

    for name, text, values in (('mixed_mode_control', 'default, rule', [0, 1]), ('mixed_mode_control', '0,1', [0, 1]),
                               ('drift_mode', 'none RATE window', [0, 1, 2]),
                               ('custom_outdoor_metric', 'rmot,rmot_alpha,monthly_mean', [1, 2, 6]),
                               ('hvac_off_with_windows_open', 'False, True', [0, 1])):
        assert forms.parse_parameter_values(text, name) == values
    assert {name: _drift_mode_code(name) for name in forms._parameter_codes('drift_mode')} == forms._parameter_codes(
        'drift_mode')
    # A decimal comma made two options, and a code that is not one failed in the simulations
    with pytest.raises(FormError, match='custom_slope: 0,3 can be one number or two'):
        forms.parse_parameter_values('0,3 0.5', 'custom_slope')
    assert forms.parse_parameter_values('80,90', 'category') == [80, 90]
    for text, message in (('5', r'mixed_mode_control takes the values 0 \(default\) and 1 \(rule\) only, not 5'),
                          ('changeover', "mixed_mode_control: 'changeover' is not a number")):
        with pytest.raises(FormError, match=message):
            forms.parametric_arguments(_parametric_form(tmp_path, parameters=[('mixed_mode_control', text)]))
    # ... nor is a range of them: the values between them are none
    with pytest.raises(FormError, match='drift_mode takes some values only .* so it needs options'):
        forms.parametric_arguments(_parametric_form(tmp_path, parameters_type='accim custom model', sampling='lhs',
                                                    parameters=[('drift_mode', '0 to 2')]))
