"""Tests for the comfort standards that follow their papers since 2026-12-29 (``notes/decisions.md``): the mean outdoor
temperature of 3 (Rijal et al., 2019), 4 and 5 (GB/T 50785-2012), 6 (Yang et al., 2020), 13 (Williamson and Daniel,
2020), 14 (de Dear et al., 2018), 15 and 16 (Rupp et al., 2018) and 21 (Pérez-Fargallo et al., 2018), which was PMOT,
the mean of 30 days of EnergyPlus, until accim 1.1.0; the setpoints of 4 and 5, within the indoor temperatures of the
standard at any outdoor temperature; the applicability limits of 4, 5, 18, 20 and 21; the static heating setpoint of 13
and 14 until midnight; the static setpoints of category 85 of 7 and 8; and comfort mode 0 of 11.

All the setpoints are compared with the table of the documentation in ``test_setpoints_of_every_standard.py``. The last
tests are those of the models of accim 1.0 and 1.1, whose code ``modify_accis`` keeps, and those of the output IDFs of
AddAccis simulated with EnergyPlus 25.1.
"""
import re
import warnings

import numpy as np
import pandas as pd
import pytest

from accim.sim.ems import program_lines as pl
from accim.sim.ems import standard_lines as sdl
from accim.sim.ems.outdoor_metric import OUTDOOR_METRICS
from accim.sim.preview import compute_setpoints

from .test_imac_r import (EPW, SAMPLE_IDF, STEPS, _add_accis, _output_idf, _programs, _run_energyplus,
                          needs_energyplus, needs_idd)
from .test_setpoints_of_every_standard import setpoints  # noqa: F401 (a fixture)

#: The comfort standards whose EMS always calculates their mean outdoor temperature, and those with its value
MEAN_OF_THE_PAPER = {4: ('rmot_7day', 0.8), 5: ('rmot_7day', 0.8), 6: ('rmot_7day', 0.8), 13: ('rmot_alpha', 0.65),
                     14: ('rmot_alpha', 0.6), 15: ('rmot_alpha', 0.6), 16: ('rmot_alpha', 0.6), 21: ('rmot_7day', 0.8)}
ZONE_1, ZONE_2 = 'Block1:Zone1', 'Block1:Zone2'


# The mean outdoor temperatures ----------------------------------------------------------------------------------------

def _daily_means():
    """The 365 daily means of the weather file, which are read here without accim."""
    hourly = pd.read_csv(EPW, skiprows=8, header=None, usecols=[6])[6].to_numpy(dtype=float)
    return hourly.reshape(-1, 24).mean(axis=1)


def _weights_of_7_days(daily, day):
    """The mean of the 7 previous days with the weights of EN 15251:2007, 1, 0.8, 0.6, 0.5, 0.4, 0.3 and 0.2, over 3.8
    (the days before 1 January are the last ones of the file)."""
    weights = (1, 0.8, 0.6, 0.5, 0.4, 0.3, 0.2)
    return sum(weight * daily[day - 1 - number] for number, weight in enumerate(weights)) / 3.8


def _running_mean(alpha):
    """T(d) = (1 - α)·Tout(d - 1) + α·T(d - 1), 200 days after any value."""
    def mean(daily, day):
        value = daily.mean()
        for previous in range(day - 200, day):
            value = (1 - alpha) * daily[previous] + alpha * value
        return value
    return mean


def test_the_mean_of_each_comfort_standard():
    for number, (name, alpha) in MEAN_OF_THE_PAPER.items():
        assert sdl.built_in_metric(number)[:2] == (name, alpha), number
        assert sdl.own_metric_inputs(number) == {'CustAST_metric': OUTDOOR_METRICS[name], 'CustAST_alpha': alpha,
                                                 'CustAST_days': 7}
    # 3 and 23: the running mean of EnergyPlus (RMOT) or, with the weather file, that of EN 16798-1 with the same alpha
    assert {number: sdl.weather_file_metric(number)[:2] for number in (3, 23)} == dict.fromkeys(
        (3, 23), ('rmot_alpha', 0.8))
    # The papers of 11 and 17 to 20 give no running mean: they keep PMOT
    assert all(sdl.built_in_metric(number) is None and sdl.weather_file_metric(number) is None
               for number in (2, 7, 8, 10, 11, 12, 17, 18, 19, 20, 22))


@pytest.mark.parametrize('number, equation', [
    (3, _running_mean(0.8)), (13, _running_mean(0.65)), (15, _running_mean(0.6)), (21, _weights_of_7_days)],
    ids=['3', '13', '15', '21'])
def test_the_values_of_the_means(number, equation):
    daily = _daily_means()
    frame = compute_setpoints(EPW, number, 80, 3)
    # (the hour 24 of a day ends at 00:00 of the next one)
    found = frame['Tout_metric'].to_numpy().reshape(365, 24)
    expected = np.array([equation(daily, day) for day in range(365)])
    np.testing.assert_allclose(found, np.repeat(expected[:, None], 24, axis=1), rtol=0, atol=0.02)
    # It is not the mean of 30 days
    assert np.abs(frame['Tout_metric'] - frame['PMOT']).iloc[24:].max() > 3


# The setpoints and the applicability limits ---------------------------------------------------------------------------

@pytest.mark.parametrize('number, category, cooling, heating, indoor', [
    (4, 1, (0.77, 12.04), (0.87, 2.76), (18, 28)), (4, 2, (0.73, 15.28), (0.91, -0.48), (16, 30)),
    (5, 1, (0.77, 9.34), (0.87, -0.31), (18, 28)), (5, 2, (0.73, 12.72), (0.91, -3.69), (16, 30))])
def test_the_setpoints_of_gb_t_50785_stay_within_its_indoor_temperatures(
        setpoints, number, category, cooling, heating, indoor):  # noqa: F811
    lowest, highest = indoor
    for mean in np.arange(-20, 45.25, 0.25):
        get = setpoints(number, category, 3, mean)
        expected = [min(max(slope * mean + intercept, low), high) for (slope, intercept), low, high in (
            (cooling, lowest + 2, highest), (heating, lowest, highest - 2))]
        assert [get('ACST'), get('AHST')] == pytest.approx(expected, abs=2e-4), mean
        # The band is never narrower than 2 K, nor leaves the indoor temperatures of the category (18 to 28 °C in I, 16
        # to 30 °C in II), and the windows open at its middle
        assert get('ACST') - get('AHST') >= 2 - 2e-4 and lowest <= get('AHST') and get('ACST') <= highest
        assert get('VST') == pytest.approx((get('ACST') + get('AHST')) / 2, abs=2e-4)


@pytest.mark.parametrize('number, category, day, limits', [
    # GB/T 50785: the mean outdoor temperatures with a line of the band within the indoor temperatures
    (4, 1, 15, (7.8, 29)), (4, 2, 15, (3.7, 31.3)), (5, 1, 15, (11.3, 32.5)), (5, 2, 15, (7.2, 34.8)),
    # Those of the summer in 18 and 20 (Oropeza-Perez et al., 2017), and that of 21, whose upper limit is 12 °C
    (18, 80, 200, (22, 34)), (18, 80, 15, (15.5, 27.5)), (20, 80, 200, (23, 40)), (21, 80, 200, (6.5, 12))])
def test_the_applicability_limits(setpoints, number, category, day, limits):  # noqa: F811
    get = setpoints(number, category, 3, 15, day=day)
    assert (get('ACSTall'), get('ACSTaul')) == (get('AHSTall'), get('AHSTaul')) == limits


def test_the_setpoints_of_21_above_its_limit_are_those_of_12_degrees(setpoints):  # noqa: F811
    at_the_limit = 12 * 0.678 + 13.51
    for mean in (12, 15, 20, 30):
        get = setpoints(21, 80, 3, mean)
        assert (get('ACST'), get('AHST')) == pytest.approx((at_the_limit + 4, at_the_limit - 4), abs=2e-4)
        # Comfort mode 2: the static setpoints of ISO 7730 out of the limits
        if mean > 12:
            get = setpoints(21, 80, 2, mean, day=200)
            assert (get('ACST'), get('AHST')) == (27, 22)


@pytest.mark.parametrize('number', [13, 14])
@pytest.mark.parametrize('mode', [0.1, 0.3, 0.5, 1.4])
def test_the_static_heating_setpoint_of_the_australian_standards_is_20_until_midnight(
        setpoints, number, mode):  # noqa: F811
    # In winter, below the applicability limits
    found = {hour: setpoints(number, 80, mode, 5, day=15, hour=hour)('AHST')
             for hour in (1 / 6, 6.0, 6 + 1 / 6, 12.0, 12.5, 18.0, 23.5, 24.0)}
    assert {hour for hour, value in found.items() if value == 18} == {1 / 6, 6.0}
    assert {hour for hour, value in found.items() if value == 20} == {6 + 1 / 6, 12.0, 12.5, 18.0, 23.5, 24.0}


@pytest.mark.parametrize('number', [7, 8])
def test_the_static_setpoints_of_category_85_are_those_of_the_table(setpoints, number):  # noqa: F811
    # Between those of 80 % (25 and 19 °C in winter, 27 and 22 °C in summer) and of 90 % (24 and 20; 26 and 23 °C)
    for day, mean, expected in ((15, 0, (24.5, 19.5)), (200, 45, (26.5, 22.5))):
        found = {}
        for category in (80, 85, 90):
            get = setpoints(number, category, 2, mean, day=day)
            found[category] = get('ACST'), get('AHST')
        assert found[85] == expected
        assert found[80][0] > found[85][0] > found[90][0] and found[80][1] < found[85][1] < found[90][1]


@pytest.mark.parametrize('category, offset', [(80, 2.72), (90, 1.5)])
def test_comfort_mode_0_of_ind_dhaka(setpoints, category, offset):  # noqa: F811
    # The static setpoints of the Indian building code, as those of the other Indian standards (7 to 10)
    from accim.sim.standards import COMFORT_STANDARDS

    assert tuple(COMFORT_STANDARDS[11].comfort_modes) == (0, 1, 2, 3)
    for mean in (0, 20, 45):
        centre = 0.078 * mean + 23.25
        for number in (7, 8, 9, 10, 11):
            get = setpoints(number, category, 0, mean)
            assert (get('ACST'), get('AHST')) == pytest.approx((centre + offset, centre - offset), abs=2e-4), number
            assert get('VST') == pytest.approx(centre, abs=2e-4)


# The models of accim 1.0 and 1.1 --------------------------------------------------------------------------------------

#: SetVST as accim 1.0.0 and 1.1.0 write it
SET_VST_OF_1_1_0 = """
set MinOutTemp = roundedAHST - MinOToffset
if (VentCtrl == 0) || (VentCtrl==2)
if ComfStand == 0
if (CurrentTime < 7)
set VST = (roundedACST+roundedAHST)/2+VSToffset
elseif (CurrentTime < 15)
set VST = 22.5+VSToffset
elseif (CurrentTime < 23)
set VST = (roundedACST+roundedAHST)/2+VSToffset
elseif (CurrentTime < 24)
set VST = (roundedACST+roundedAHST)/2+VSToffset
endif
elseif ComfStand == 1 || ComfStand == 10
if (RMOT >= AHSTall) && (RMOT <= ACSTaul)
set VST = ComfTemp+VSToffset
else
set VST = (roundedACST+roundedAHST)/2+VSToffset
endif
elseif ComfStand == 4 || ComfStand == 5 || ComfStand == 6
if (PMOT >= AHSTall) && (PMOT <= ACSTaul)
set VST = (roundedACST+roundedAHST)/2+VSToffset
else
set VST = 0
endif
else
if (PMOT >= AHSTall) && (PMOT <= ACSTaul)
set VST = ComfTemp+VSToffset
else
set VST = (roundedACST+roundedAHST)/2+VSToffset
endif
endif
elseif (VentCtrl == 1) || (VentCtrl==3)
set VST = roundedAHST+VSToffset
endif
""".strip().splitlines()


def _model_of_accim_1_1(tmp_path, monkeypatch, number, category):
    """An output IDF with the comfort standard as accim 1.1 wrote it: its code reads PMOT, without the EMS code of the
    outdoor metric nor its inputs, and SetVST is that of that version."""
    from accim.sim.accis import load_idf
    from accim.sim.ems.outdoor_metric import has_outdoor_metric_code, set_outdoor_metric_code
    from accim.sim.ems.programs import set_program_lines

    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        [path] = _add_accis(tmp_path / 'model', monkeypatch, comfort_standard=[number], category=[category]).values()
    idf = load_idf(path)
    set_outdoor_metric_code(idf, False)
    for program in idf.idfobjects['EnergyManagementSystem:Program']:
        lines = [re.sub('Tout_metric|RMOT', 'PMOT', str(line).strip()) for line in program.fieldvalues[2:]
                 if 'CustAST_' not in str(line) and 'Tout_metric =' not in str(line)]
        set_program_lines(program, SET_VST_OF_1_1_0 if program.Name == 'SetVST' else lines)
    assert not has_outdoor_metric_code(idf)
    return idf


def _messages(caught):
    return [str(warning.message) for warning in caught if issubclass(warning.category, UserWarning)]


def test_the_ventilation_setpoint_of_the_earlier_versions():
    assert list(pl.SET_VST_OF_EARLIER_VERSIONS) == SET_VST_OF_1_1_0


@needs_idd
@pytest.mark.parametrize('number, category', [(13, 80), (4, 1), (3, 80)])
def test_modify_accis_keeps_the_code_of_the_models_of_accim_1_1(tmp_path, monkeypatch, number, category):
    from accim.sim.accis import modify_accis
    from accim.sim.ems.outdoor_metric import has_outdoor_metric_code, standards_of_earlier_versions

    idf = _model_of_accim_1_1(tmp_path, monkeypatch, number, category)
    assert standards_of_earlier_versions(idf) == {number}
    before = _programs(idf)
    # The code of the comfort standard stays, without the objects of its mean, which nothing would read, nor a warning
    # that says that the model has it
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        modify_accis(idf, comfort_standard=number, category_cooling_offset=0.5)
    assert not _messages(caught) and not has_outdoor_metric_code(idf)
    after = _programs(idf)
    assert {name for name in before if before[name] != after[name]} <= {
        'SetInputData_Block1_Zone1', 'SetInputData_Block1_Zone2'} and set(before) == set(after)
    assert not any('CustAST_metric' in line for line in after['SetInputData_Block1_Zone1'])
    # The weather file does nothing in them, and it says so
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        modify_accis(idf, epw=str(EPW))
    [message] = _messages(caught)
    assert f'({number})' in message and 'changes nothing' in message and 'PMOT' in message
    assert _programs(idf) == after and not has_outdoor_metric_code(idf)


@needs_idd
@pytest.mark.parametrize('number, category', [(13, 80), (4, 1), (3, 80)])
def test_modify_accis_writes_all_the_code_when_a_zone_gets_another_comfort_standard(
        tmp_path, monkeypatch, number, category):
    from accim.sim.accis import modify_accis
    from accim.sim.ems.outdoor_metric import has_outdoor_metric_code, standards_of_earlier_versions

    idf = _model_of_accim_1_1(tmp_path, monkeypatch, number, category)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        modify_accis(idf, zone_arguments={ZONE_2: {'comfort_standard': 2, 'category': 80, 'comfort_mode': 3}})
    messages = _messages(caught)
    # The zone that keeps its comfort standard has other setpoints: those of this version
    assert sum('is written again with this version of accim' in message and f'({number})' in message
               for message in messages) == 1
    # And the warning of the mean without the weather file: that of the EMS, or that of EnergyPlus for JPN Rijal
    begins = 'CEN 15251 that EnergyPlus' if number == 3 else 'begins with the running mean of ASHRAE 55'
    assert sum(begins in message for message in messages) == 1 and len(messages) == 2
    assert standards_of_earlier_versions(idf) == set() and has_outdoor_metric_code(idf) == (number != 3)
    programs = _programs(idf)
    read = 'RMOT' if number == 3 else 'Tout_metric'
    assert any(read in line for name, lines in programs.items() if name.startswith(f'SetAST_CS{number}_')
               for line in lines)
    assert programs['SetVST'][:2] == list(pl.SET_VST[:2]) and 'elseif ComfMod < 1' in programs['SetVST']
    assert 'set VST = 0' not in programs['SetVST']


@needs_idd
@pytest.mark.parametrize('number, comfort_mode, program, now, then, changes', [
    (10, 3, 'SetAST_CS10_', 'PMOT*0.42', 'RMOT*0.42', True),
    (18, 3, 'SetAppLimits', 'set AHSTall = 22', 'set AHSTall = 23', True),
    # Only the comfort modes of the zones count
    (7, 2, 'SetAST_CS7_', 'set ACST = 26.5+ACSTtol', 'set ACST = 27.89+ACSTtol', True),
    (7, 3, 'SetAST_CS7_', 'set ACST = 26.5+ACSTtol', 'set ACST = 27.89+ACSTtol', False)])
def test_the_comfort_standards_whose_code_read_the_same_mean(
        tmp_path, monkeypatch, number, comfort_mode, program, now, then, changes):
    # Those of accim 1.1 whose code is written again with other setpoints, although their mean is not calculated by the
    # EMS: the warning names them too
    from accim.sim.accis import load_idf, modify_accis
    from accim.sim.ems.programs import get_program_lines, set_program_lines, standards_with_other_setpoints

    [path] = _add_accis(tmp_path / 'model', monkeypatch, comfort_standard=[number], category=[80],
                        comfort_mode=[comfort_mode]).values()
    idf = load_idf(path)
    assert standards_with_other_setpoints(idf, {number: [0, 1, 2, 3]}) == set()
    replaced = 0
    for own in idf.idfobjects['EnergyManagementSystem:Program']:
        if own.Name.startswith(program):
            lines = get_program_lines(own)
            replaced += sum(now in line for line in lines)
            set_program_lines(own, [line.replace(now, then) for line in lines])
    assert replaced
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        modify_accis(idf, zone_arguments={ZONE_2: {'comfort_standard': 2, 'category': 80, 'comfort_mode': 3}})
    messages = _messages(caught)
    assert len(messages) == changes and all(f'({number})' in message and 'is written again' in message
                                            for message in messages)
    assert standards_with_other_setpoints(idf, {number: [0, 1, 2, 3], 2: [3]}) == set()


@needs_idd
def test_the_code_of_this_version_is_that_of_its_models():
    from accim.sim.accis import add_accis_to_idf, load_idf
    from accim.sim.ems.outdoor_metric import set_weather_file_lines
    from accim.sim.ems.programs import standards_with_other_setpoints
    from accim.sim.ems.setast import MODULAR_COMFORT_MODES

    idf = load_idf(SAMPLE_IDF)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(idf, script_type='vrf_ac', supply_air_temp_input_method='temperature difference',
                         output_type='simplified', output_frequencies=['hourly'], keep_existing_outputs=False,
                         setpoint_type='temperature', verbose=False)
    assert standards_with_other_setpoints(idf, MODULAR_COMFORT_MODES) == set()
    # JPN Rijal and JPN Aqilah 2025 with the mean of the weather file
    set_weather_file_lines(idf, True)
    assert standards_with_other_setpoints(idf, MODULAR_COMFORT_MODES) == set()


@needs_idd
def test_a_model_of_accim_1_1_whose_zones_leave_the_comfort_standard(tmp_path, monkeypatch):
    # No zone keeps it: no warning of the setpoints that change
    from accim.sim.accis import modify_accis

    idf = _model_of_accim_1_1(tmp_path, monkeypatch, 13, 80)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        modify_accis(idf, comfort_standard=2, category=80, comfort_mode=3)
    assert not _messages(caught)


@needs_idd
def test_the_parametric_module_with_a_model_of_accim_1_1(tmp_path, monkeypatch):
    pytest.importorskip('besos')
    from accim.parametric_and_optimisation.funcs_for_besos import param_accis
    from accim.sim.ems.outdoor_metric import has_outdoor_metric_code

    idf = _model_of_accim_1_1(tmp_path, monkeypatch, 13, 80)
    # The parameter comfort_standard: the code of all the runs of a study is that of this version, also in those of the
    # comfort standard of the model, with a warning. Until the review of 2026-12-29, this one kept the code of accim 1.1
    # and the others had the new one, which cannot be compared
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        param_accis.modify_ComfStand(idf, 13)
    messages = _messages(caught)
    assert sum('in the runs of the parameter comfort_standard' in message and '(13)' in message
               for message in messages) == 1
    assert sum('begins with the running mean of ASHRAE 55' in message for message in messages) == 1
    assert len(messages) == 2 and has_outdoor_metric_code(idf)
    assert 'elseif ComfMod < 1' in _programs(idf)['SetVST']
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        param_accis.modify_ComfStand(idf, 21)
    assert not any('earlier version' in message for message in _messages(caught)) and has_outdoor_metric_code(idf)


# EnergyPlus -----------------------------------------------------------------------------------------------------------

@needs_energyplus
@pytest.mark.parametrize('first, second, begin', [
    ((4, 1, 3), (5, 2, 3), (1, 8)), ((13, 80, 1.4), (14, 90, 0.3), (7, 1)), ((15, 80, 2), (21, 90, 2), (4, 1)),
    ((3, 80, 2), (6, 90, 2), (1, 8)), ((11, 80, 0), (7, 85, 2), (7, 1))],
    ids=['4 and 5', '13 and 14', '15 and 21', '3 and 6', '11 and 7'])
def test_the_comfort_standards_in_energyplus(tmp_path, monkeypatch, capsys, first, second, begin):
    from accim.utils.verification import verify_accim_simulation

    names = ('comfort_standard', 'category', 'comfort_mode')
    folder = tmp_path / 'model'
    model = _output_idf(folder, monkeypatch, begin, (begin[0], begin[1] + 4), 'timestep', epw=str(EPW),
                        **{name: [value] for name, value in zip(names, first)},
                        zone_arguments={ZONE_2: dict(zip(names, second))})
    results = _run_energyplus(model, folder / 'out')
    assert len(results) == 5 * 24 * STEPS
    capsys.readouterr()
    mismatches = verify_accim_simulation(str(folder / 'out' / 'run.eso'), str(model), epw=str(EPW))
    output = capsys.readouterr().out
    # (check 2, that of the windows, needs the detailed outputs)
    assert len(mismatches) == 0 or not mismatches['check'].str.match('Check4').any(), output
    for zone, (number, category, mode) in (('Block1_Zone1', first), ('Block1_Zone2', second)):
        checks = ['Check4_ACST', 'Check4_AHST']
        if number in MEAN_OF_THE_PAPER or number == 3:
            checks.append('Check4_Tout_metric')
        for check in checks:
            assert re.search(rf"'{zone}' {check} \(.*\): 0 mismatch\(es\) in {len(results)} timesteps", output), (
                zone, check, output)
        # The setpoints of EnergyPlus are those that compute_setpoints calculates with the weather file, from the first
        # timestep
        expected = compute_setpoints(EPW, number, category, mode, frequency='timestep',
                                     start_date=f'{begin[1]:02d}/{begin[0]:02d}').iloc[:len(results)]
        for column, variable in (('ACSTnoTol', 'Cooling'), ('AHSTnoTol', 'Heating')):
            found = results[f'EMS:Adaptive {variable} Setpoint Temperature_No Tolerance_{zone} [C](TimeStep)']
            # (PMOT, in the static setpoints of the Indian building code, is that of the previous timestep)
            rows = slice(1, None) if number == 11 else slice(None)
            np.testing.assert_allclose(found.to_numpy()[rows], expected[column].to_numpy()[rows], rtol=0, atol=2e-3)
