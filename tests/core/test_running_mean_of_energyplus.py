# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The running mean outdoor temperature of CEN 15251 of EnergyPlus 9.5 and before, whose weights are the other way
round (accim.sim.ems.running_mean): who follows it, the warnings, the note of the verification, and the values
themselves with EnergyPlus 9.4 and 9.6."""
import shutil
import subprocess
import sys
import warnings
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from accim.energyplus import find_energyplus, idd_path
from accim.sim.ems.running_mean import (
    has_wrong_running_mean, reads_running_mean, running_mean_note, warn_running_mean, warn_running_mean_of_model,
    warn_running_mean_of_study, zones_with_running_mean)

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
SAMPLE_IDF = SAMPLES / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf'
SEVILLE = ROOT / 'tests' / 'test_data' / 'seville_2025.epw'
WARNING = 'does not calculate the running mean outdoor temperature of CEN 15251'
needs_energyplus = pytest.mark.skipif(not Path(idd_path('25.1')).exists() or not SAMPLE_IDF.exists(),
                                      reason='needs the IDD of EnergyPlus 25.1 and the sample files')


@pytest.mark.parametrize('version, wrong', [
    ('9.1', True), ('9.5', True), ('9.4.0', True), ((9, 4, 0), True), ([9, 5], True), ('9.6', False), ('9.6.0', False),
    ((9, 6, 0), False), ('22.1', False), ('25.1', False), ((26, 2, 0), False), (None, False), ('auto', False),
    ('9', False),
])
def test_the_versions_of_the_wrong_running_mean(version, wrong):
    assert has_wrong_running_mean(version) is wrong


def test_the_comfort_standards_that_follow_it():
    from accim.sim.standards import COMFORT_STANDARDS

    assert {number for number in COMFORT_STANDARDS if reads_running_mean(number, 3)} == {1, 3, 23}
    assert {number for number in COMFORT_STANDARDS if reads_running_mean(number, 3, weather_file=True)} == {1}
    # The setpoints of the comfort mode 0 are static
    assert not any(reads_running_mean(number, 0) for number in COMFORT_STANDARDS)
    # Only the custom model has the outdoor metric that it is given, by its name or by its number in the EMS
    assert reads_running_mean(99, 3, 'rmot') and reads_running_mean(99, 3, 1) and reads_running_mean(1, 3, 'pmot')
    assert not any(reads_running_mean(99, 3, metric) for metric in ('pmot', 'rmot_alpha', 'rmot_7day', 0, 2, None))
    assert not reads_running_mean(2, 3, 'rmot')
    assert not reads_running_mean(None) and not reads_running_mean('1, 2')


def test_a_registered_comfort_standard_that_follows_it(tmp_path):
    from accim.sim.standards import load_comfort_standards, unregister_comfort_standard

    data = ROOT / 'accim' / 'sample_files' / 'comfort_standards' / 'qat_indraganti2018_hvac.yaml'
    text = data.read_text(encoding='utf-8')
    assert 'outdoor_metric: rmot_alpha' in text
    of_energyplus = tmp_path / 'qat.yaml'
    of_energyplus.write_text(text.replace('outdoor_metric: rmot_alpha', 'outdoor_metric: rmot'), encoding='utf-8')
    for path, follows in ((data, False), (of_energyplus, True)):
        [definition] = load_comfort_standards(path)
        try:
            assert reads_running_mean(definition.number, 3) is follows
        finally:
            unregister_comfort_standard(definition.number)


def test_the_warning():
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        warn_running_mean('9.6', 'INT EN16798')
        warn_running_mean(None, 'INT EN16798')
    with pytest.warns(UserWarning, match='EnergyPlus 9.4 ' + WARNING) as caught:
        warn_running_mean((9, 4, 0), 'INT EN16798 (comfort standard 1)')
    [warning] = caught
    assert warning.filename == __file__
    for text in ('The setpoints of INT EN16798 (comfort standard 1) follow it', 'update_idf_version', 'rmot_alpha'):
        assert text in str(warning.message)
    assert running_mean_note('9.5').startswith('EnergyPlus 9.5 ')


@pytest.fixture
def model(tmp_path):
    """The sample model with the ACCIS, of EnergyPlus 25.1."""
    from accim.sim.accis import add_accis_to_idf, load_idf

    shutil.copy(SAMPLE_IDF, tmp_path / 'TestModel.idf')
    idf = load_idf(tmp_path / 'TestModel.idf')
    add_accis_to_idf(idf, script_type='vrf_mm', supply_air_temp_input_method='temperature difference',
                     output_type='simplified', output_frequencies=['hourly'], keep_existing_outputs=False,
                     setpoint_type='temperature', verbose=False)
    return idf


def _of_version(monkeypatch, version):
    from eppy.modeleditor import IDF

    monkeypatch.setattr(IDF, 'idd_version', version)


@needs_energyplus
def test_modify_accis_says_it_with_the_versions_that_have_it(model, monkeypatch):
    from accim.sim.accis import modify_accis

    with warnings.catch_warnings():
        warnings.filterwarnings('error', message='.*' + WARNING)
        modify_accis(model, comfort_standard=1, category=2, comfort_mode=3, hvac_mode=2)
    zones = zones_with_running_mean(model)
    assert sorted(zones) == ['Block1_Zone1', 'Block1_Zone2']
    _of_version(monkeypatch, (9, 4, 0))
    with pytest.warns(UserWarning, match='EnergyPlus 9.4 ' + WARNING) as caught:
        modify_accis(model, category=3)
    found = [warning for warning in caught if WARNING in str(warning.message)]
    assert len(found) == 1 and found[0].filename == __file__ and str(zones) in str(found[0].message)
    # One of the zones has another comfort standard, and the other one the static setpoints
    with pytest.warns(UserWarning, match=WARNING) as caught:
        modify_accis(model, zone_arguments={'Block1:Zone1': {'comfort_standard': 2, 'category': 80}})
    assert "the zones ['Block1_Zone2'] follow it" in str([w for w in caught if WARNING in str(w.message)][0].message)
    with warnings.catch_warnings():
        warnings.filterwarnings('error', message='.*' + WARNING)
        modify_accis(model, zone_arguments={'Block1:Zone2': {'comfort_mode': 0}})
        assert zones_with_running_mean(model) == []
        # What the guide says to do in those versions
        modify_accis(model, comfort_standard=99, comfort_mode=3, category=80, custom_slope=0.33, custom_intercept=18.8,
                     custom_cooling_offset=3, custom_heating_offset=-4,
                     custom_cooling_lower_limit=10, custom_cooling_upper_limit=30,
                     custom_heating_lower_limit=10, custom_heating_upper_limit=30,
                     custom_outdoor_metric='rmot_alpha', epw=str(SEVILLE))
        assert zones_with_running_mean(model) == []
    with pytest.warns(UserWarning, match=WARNING):
        modify_accis(model, custom_outdoor_metric='rmot')
    assert zones_with_running_mean(model) == zones


@needs_energyplus
def test_the_studies_say_it(model, monkeypatch):
    from accim.sim.accis import modify_accis

    modify_accis(model, comfort_standard=2, category=80, comfort_mode=3, hvac_mode=2)

    def caught(**parameters):
        with warnings.catch_warnings(record=True) as found:
            warnings.simplefilter('always')
            warn_running_mean_of_study([None, model, model], parameters)
        return [str(warning.message) for warning in found]

    assert caught(comfort_standard=[1, 2]) == []
    _of_version(monkeypatch, (9, 4, 0))
    assert caught(comfort_standard=[0, 2, 7]) == caught(custom_outdoor_metric=['pmot', 'rmot_alpha']) == caught() == []
    # Once for all the models
    for parameters in ({'comfort_standard': [1, 2]}, {'comfort_standard': {3}}, {'custom_outdoor_metric': ['rmot']}):
        [message] = caught(**parameters)
        assert WARNING in message and 'some simulations of the study' in message
    # The comfort standard of the models, which the study does not change
    with pytest.warns(UserWarning, match=WARNING):
        modify_accis(model, comfort_standard=1, category=2)
    assert len(caught(ventilation_setpoint_offset=[0, 1])) == 1
    with pytest.warns(UserWarning, match=WARNING):
        warn_running_mean_of_model(model)


def test_add_accis_looks_at_all_its_arguments():
    from accim.sim.accis import _warn_running_mean_of_energyplus

    def caught(version='9.4', zone_arguments=None, regimes=(), epw=None, **arguments):
        with warnings.catch_warnings(record=True) as found:
            warnings.simplefilter('always')
            _warn_running_mean_of_energyplus(
                version, {'comfort_mode': [3], 'custom_outdoor_metric': 'pmot', **arguments}, zone_arguments or {},
                regimes, epw)
        return [str(warning.message) for warning in found]

    [message] = caught(comfort_standard=[1, 2, 3])
    assert 'INT EN16798 (comfort standard 1) and JPN Rijal (comfort standard 3)' in message
    [message] = caught(comfort_standard=[1, 3], epw='Seville.epw')
    assert 'INT EN16798 (comfort standard 1) follow it' in message
    assert caught(comfort_standard=[1, 3], version='9.6') == caught(comfort_standard=[2, 99]) == []
    assert caught(comfort_standard=[1], comfort_mode=[0]) == []
    assert len(caught(comfort_standard=[1], comfort_mode=[0, 3])) == 1
    assert len(caught(comfort_standard=[99], custom_outdoor_metric='rmot')) == 1
    assert len(caught(comfort_standard=[99], regimes=[SimpleNamespace(outdoor_metric=None),
                                                      SimpleNamespace(outdoor_metric='rmot')])) == 1
    assert len(caught(comfort_standard=[2], zone_arguments={'Zone1': {'comfort_standard': 1}})) == 1


_SIMULATE = """
import contextlib, io, os, subprocess, sys, warnings
os.chdir(sys.argv[1])
from pathlib import Path
from accim.energyplus import find_energyplus
from accim.sim import accis
from accim.utils.verification import verify_accim_simulation
version = sys.argv[2]
idf = accis.load_idf('M.idf')
[period] = idf.idfobjects['RunPeriod']
period.Begin_Month, period.Begin_Day_of_Month, period.End_Month, period.End_Day_of_Month = 7, 8, 7, 14
idf.save()
with warnings.catch_warnings(record=True) as caught, contextlib.redirect_stdout(io.StringIO()):
    warnings.simplefilter('always')
    accis.AddAccis(idfs=['M.idf'], script_type='vrf_ac', comfort_standard=[1], category=[2], comfort_mode=[3],
                   supply_air_temp_input_method='temperature difference', output_type='detailed',
                   output_frequencies=['hourly'], keep_existing_outputs=False, setpoint_type='temperature',
                   verbose=False, confirm=True)
Path('warnings.txt').write_text('\\n'.join(str(warning.message) for warning in caught), encoding='utf-8')
[model] = [path for path in Path('.').glob('*.idf') if path.name != 'M.idf']
model.rename('in.idf')
executable = find_energyplus(version) / ('energyplus.exe' if os.name == 'nt' else 'energyplus')
subprocess.run([str(executable), '-r', '-x', '-w', 'S.epw', '-d', 'out', 'in.idf'], capture_output=True,
               stdin=subprocess.DEVNULL)
text = io.StringIO()
with contextlib.redirect_stdout(text):
    found = verify_accim_simulation('out/eplusout.eso', 'in.idf', eplus_install_dir=str(find_energyplus(version)),
                                    epw='S.epw')
Path('verification.txt').write_text(text.getvalue(), encoding='utf-8')
found.to_csv('mismatches.csv', index=False)
"""


def _with(version, *values):
    """The values of a case that needs EnergyPlus of this version and its sample model."""
    sample = SAMPLES / SAMPLE_IDF.name.replace('V2510', f'V{version.replace(".", "")}0')
    return pytest.param(version, sample, *values, id=version, marks=pytest.mark.skipif(
        find_energyplus(version, required=False) is None or not sample.exists(),
        reason=f'needs EnergyPlus {version} and the sample files'))


@pytest.mark.parametrize('version, sample, of_the_running_mean', [_with('9.4', 0.2), _with('9.6', 0.8)])
def test_the_running_mean_that_energyplus_gives(tmp_path, version, sample, of_the_running_mean):
    """The values of both versions follow the two formulas, and accim says it with the first one."""
    shutil.copy(sample, tmp_path / 'M.idf')
    shutil.copy(SEVILLE, tmp_path / 'S.epw')
    (tmp_path / 'simulate.py').write_text(_SIMULATE, encoding='utf-8')
    done = subprocess.run([sys.executable, str(tmp_path / 'simulate.py'), str(tmp_path), version], capture_output=True,
                          text=True, cwd=ROOT, stdin=subprocess.DEVNULL)
    assert done.returncode == 0, done.stderr[-3000:]
    table = pd.read_csv(tmp_path / 'out' / 'eplusout.csv')
    table = table[table.iloc[:, 0].str.strip().str.match(r'07/(0[89]|1[0-4]) ')]
    [running_mean, *_] = [table[column].to_numpy(float)[12::24] for column in table.columns
                          if 'CEN 15251 Adaptive Model Running Average Outdoor Air Temperature' in column]
    [outdoor] = [table[column].to_numpy(float).reshape(-1, 24).mean(axis=1) for column in table.columns
                 if column.startswith('Environment:Site Outdoor Air Drybulb Temperature')]
    assert len(running_mean) == len(outdoor) == 7
    expected, other = (weight * running_mean[:-1] + (1 - weight) * outdoor[:-1]
                       for weight in (of_the_running_mean, 1 - of_the_running_mean))
    # (EnergyPlus takes the temperatures of the first timestep of each hour)
    np.testing.assert_allclose(running_mean[1:], expected, atol=0.1)
    assert np.abs(running_mean[1:] - other).max() > 1
    said = WARNING in (tmp_path / 'warnings.txt').read_text(encoding='utf-8')
    noted = WARNING in (tmp_path / 'verification.txt').read_text(encoding='utf-8')
    mismatches = pd.read_csv(tmp_path / 'mismatches.csv')
    of_the_mean = mismatches['check'].eq('Check4_RMOT').sum()
    assert (said, noted, of_the_mean > 0) == ((True,) * 3 if version == '9.4' else (False,) * 3)


if __name__ == '__main__':
    sys.exit(pytest.main([__file__, '-v']))
