"""The warning of the models whose design days are much milder than the weather files that simulate them
(accim.sim.design_days): EnergyPlus sizes their HVAC systems with the design days, whatever the weather file is.
tests/parametric_and_optimisation/test_design_days_of_the_studies.py has those of the parametric module."""
import io
import re
import shutil
import warnings
from pathlib import Path

import pytest

from accim.run import run_ep
from accim.sim import design_days
from accim.sim.design_days import DesignDaysWarning, warn_mild_design_days

from ._optional import read_model
from .test_outdoor_metric import _write_epw, needs_idd
from .test_run_unattended import needs_api

SAMPLES = Path(__file__).resolve().parents[2] / 'accim' / 'sample_files'
TEST_MODEL, RESIDENTIAL = (SAMPLES / 'sample IDFs' / 'input_IDFs' / name for name in (
    'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf', 'OSM_TestResidentialUnit_v01_onlygeometry.idf'))
MADRID, AHMEDABAD = (40.45, -3.55), (23.02, 72.59)
#: A model of Madrid whose design days have 35 and 0 °C, with a heating and a cooling coil that EnergyPlus sizes
MODEL = """
Version, 25.1;
SimulationControl, Yes, No, No, No, Yes;
Site:Location, Madrid, 40.45, -3.55, 1, 582;
SizingPeriod:DesignDay, Summer of June, 6, 21, SummerDesignDay, 33, 12;
SizingPeriod:DesignDay, Summer, 7, 21, SummerDesignDay, 35, 14;
SizingPeriod:DesignDay, Winter, 1, 21, WinterDesignDay, 0, 0;
Coil:Cooling:DX:SingleSpeed, Cooling Coil, On, Autosize;
Coil:Heating:Electric, Heating Coil, On, 1, AutoSize;
"""
VRF = MODEL.replace('Coil:Cooling:DX:SingleSpeed', 'Coil:Cooling:DX:VariableRefrigerantFlow').replace(
    'Coil:Heating:Electric', 'Coil:Heating:DX:VariableRefrigerantFlow')
COILS = re.compile(r'(?m)^Coil:.*\n')


@pytest.fixture(autouse=True)
def nothing_told(monkeypatch):
    """Each test is a session of its own."""
    monkeypatch.setattr(design_days, '_TOLD', set())


def _epw(folder, name, hot, cold=10.0, place=AHMEDABAD):
    """A weather file with 35 hours, 0.4 % of them, above ``hot``, and as many below ``cold``."""
    path = _write_epw(folder / name, [hot + 5] * 35 + [hot] + [(hot + cold) / 2] * 8688 + [cold] + [cold - 5] * 35)
    lines = path.read_text(encoding='utf-8').split('\n')
    lines[0] = f'LOCATION,Place,-,ESP,IWEC,000000,{place[0]},{place[1]},1.0,10.0'
    path.write_text('\n'.join(lines), encoding='utf-8')
    return path


def _told(*models):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        warn_mild_design_days([(name, io.StringIO(text), epws) for name, text, epws in models])
    assert {w.category for w in caught} <= {DesignDaysWarning}
    return [str(w.message) for w in caught]


def test_the_temperatures_of_a_weather_file(tmp_path):
    path = _epw(tmp_path, 'weather.epw', 40.5, -8.5)
    assert design_days._weather_of(str(path)) == (40.5, -8.5, AHMEDABAD)
    # The hours without a temperature have 99.9, and a file can have no place
    _write_epw(path, [99.9] * 8510 + [n / 10 for n in range(250)])
    assert design_days._weather_of(str(path)) == (24.8, 0.1, None)
    path.write_text('not a weather file')
    assert design_days._weather_of(str(path)) is None
    assert design_days._weather_of(str(tmp_path / 'missing.epw')) is None


def test_the_message_has_the_models_the_weather_files_and_what_to_do(tmp_path):
    hot, hotter = _epw(tmp_path, 'hot.epw', 39.0), _epw(tmp_path, 'hotter.epw', 42.4, -6.1)
    mild = _epw(tmp_path, 'mild.epw', 38.0, -6.0)
    [message] = _told(('a[CS_1.idf', MODEL, [mild, hot, hotter]), ('a[CS_2.idf', MODEL, [hot]),
                      ('b.idf', VRF, [hotter]))
    assert ('\n- a (2 IDFs), whose hottest design day has 35.0 °C: hotter.epw (42.4 °C), hot.epw (39.0 °C)\n'
            '- a, whose coldest design day has 0.0 °C: hotter.epw (-6.1 °C)\n'
            # The heating of a VRF system has the capacity of its cooling
            '- b, whose hottest design day has 35.0 °C: hotter.epw (42.4 °C)\n'
            '0.4 % of the hours of a weather file' in message)
    assert 'mild.epw' not in message and 'the energy is not that of systems sized for that weather' in message
    assert 'SizingPeriod:DesignDay and Site:Location of its .ddy file, one IDF for each place' in message
    assert 'Maximum Dry-Bulb Temperature' not in message


def test_the_weather_files_of_the_future_of_the_same_place_have_another_remedy(tmp_path):
    # Their .ddy file, if there is one, has the design days of today
    future = [_epw(tmp_path, f'RCP85_{year}.epw', 38.1 + number, place=(40.41, -3.68))
              for number, year in enumerate(range(2030, 2100, 10))]
    [message] = _told(('a.idf', MODEL, future[:1]))
    assert '.ddy' not in message and 'RCP85_2030.epw is of the place of the design days, in another climate' in message
    assert 'Maximum Dry-Bulb Temperature' in message and 'accim.sim.design_days.DesignDaysWarning' in message
    # Those of another place too, and no more than five of each
    [message] = _told(('a.idf', MODEL, [*future, _epw(tmp_path, 'hot.epw', 50)]))
    assert ' hot.epw (50.0 °C), RCP85_2090.epw (44.1 °C), ' in message
    assert 'RCP85_2060.epw (41.1 °C), and 2 more\n' in message and '.ddy file' in message
    assert 'RCP85_2050.epw, and 1 more are of the place of the design days' in message


@pytest.mark.parametrize('text', [
    pytest.param(re.sub('(?i)autosize', '3000', MODEL), id='sizes of the user'),
    pytest.param(re.sub(r'(?m)^SizingPeriod.*\n', '', MODEL), id='no design days'),
    pytest.param(MODEL + 'SizingPeriod:WeatherFileDays, Hot, 7, 1, 7, 7, SummerDesignDay, No, Yes;', id='its weeks'),
    pytest.param(MODEL.replace('SimulationControl, Yes', 'SimulationControl, No'), id='no zone sizing'),
    pytest.param(COILS.sub('', MODEL) + 'Sizing:System, Loop, Sensible, Autosize;', id='no HVAC systems'),
    pytest.param(COILS.sub('', MODEL) + 'ZoneHVAC:IdealLoadsAirSystem, Ideal, , , , , 50, 13, NoLimit, Autosize;',
                 id='ideal loads without limits'),
    pytest.param(MODEL + 'EnergyManagementSystem:Program, SetInputData, set ComfStand = 1, set HVACmode = 1;',
                 id='natural ventilation'),
    pytest.param(MODEL.replace('35, 14', 'hot, 14'), id='an IDF that EnergyPlus does not read'),
])
def test_the_models_that_are_not_in_danger(tmp_path, text):
    epw = _epw(tmp_path, 'weather.epw', 45, -20)
    assert _told(('a.idf', text, [epw])) == []
    assert len(_told(('a.idf', MODEL, [epw, tmp_path / 'missing.epw']))) == 1


@pytest.mark.parametrize('objects', [
    'ZoneHVAC:IdealLoadsAirSystem, Ideal, , , , , 50, 13, LimitCapacity, , Autosize;',
    'Coil:Cooling:Water, Coil, On, Autosize;',
    'Coil:Cooling:Water, Coil, On, Autosize;\nEnergyManagementSystem:Program, SetInputData, set HVACmode = 2;'])
def test_the_models_that_are_in_danger(tmp_path, objects):
    [message] = _told(('a.idf', COILS.sub('', MODEL) + objects, [_epw(tmp_path, 'weather.epw', 45, -20)]))
    assert ('coldest' in message) == ('Ideal' in objects)


def test_each_pair_is_told_once_and_each_weather_file_is_read_once(tmp_path, monkeypatch):
    from accim.sim import preview

    reads, read = [], preview.read_epw_dry_bulb
    monkeypatch.setattr(preview, 'read_epw_dry_bulb', lambda path: reads.append(path) or read(path))
    hot, hotter = _epw(tmp_path, 'hot.epw', 40), _epw(tmp_path, 'hotter.epw', 41)
    assert len(_told(('a', MODEL, [hot]))) == 1  # AddAccis, and run_ep after it
    assert _told(*((f'a[CS_{n}.idf', MODEL, [hot]) for n in range(50))) == []
    [message] = _told(('a[CS_1.idf', MODEL, [hot, hotter]), ('b.idf', MODEL, [hot]))
    assert '- a, whose hottest design day has 35.0 °C: hotter.epw (41.0 °C)\n- b, ' in message
    assert reads == [str(hot), str(hotter)]
    # Other design days, and another weather file with the same name
    assert len(_told(('a', MODEL.replace('35, 14', '36, 14'), [hot]))) == 1
    _epw(tmp_path, 'hot.epw', 42.5)
    assert 'hot.epw (42.5 °C)' in _told(('a', MODEL, [hot]))[0] and len(reads) == 3


@needs_idd
def test_an_idf_object_is_looked_at_with_its_changes(tmp_path):
    idf = read_model(TEST_MODEL)
    coil = idf.newidfobject('Coil:Cooling:Water', Name='Coil', Design_Water_Flow_Rate='autosize')
    with pytest.warns(DesignDaysWarning, match='whose hottest design day has 38.2 °C: hot.epw'):
        warn_mild_design_days([('model', idf, [_epw(tmp_path, 'hot.epw', 45)])])
    # (its read(), which eppy gives it, reads the file again, without the coil)
    assert list(idf.idfobjects['Coil:Cooling:Water']) == [coil]


@pytest.mark.parametrize('model, folder, told', [
    # The weather file of Seville is 0.8 K hotter than the design day of the sample model, which is of Madrid
    (TEST_MODEL, 'comfort_standards_registry', []),
    (TEST_MODEL, 'runEp', []),
    # That of these studies is of a hot year: 2.0 K more than the design day of Seville of their model
    (RESIDENTIAL, 'parametric_and_optimisation_examples', []),
    (TEST_MODEL, 'research_paper_case_study_v0-7-3', ['RCP852100_Ahmedabad-hour.epw (46.9 °C)',
                                                      'Current_Ahmedabad-hour.epw (42.4 °C)']),
])
def test_the_examples_of_the_documentation(model, folder, told):
    epws = sorted((SAMPLES / 'jupyter_notebooks' / folder).glob('*.epw'))
    if not (model.exists() and epws):
        pytest.skip('needs the sample files of the repository')
    # (some models have no HVAC systems before AddAccis)
    found = _told((model.name, model.read_text(encoding='utf-8') + 'Coil:Cooling:Water, Coil, On, Autosize;', epws))
    assert [re.findall(r'(?m)^- .* °C: (.*)$', text) for text in found] == ([[', '.join(told)]] if told else [])


@pytest.mark.parametrize('backend', ['ems', pytest.param('api', marks=needs_api)])
def test_run_ep_warns_once_before_the_simulations(tmp_path, monkeypatch, capsys, backend):
    for name in ('a[CS_1.idf', 'a[CS_2.idf', 'b[CS_1.idf', 'not of accim.idf'):
        (tmp_path / name).write_text(MODEL.replace('35, 14', '30, 14') if name[0] == 'n' else MODEL)
    _epw(tmp_path, 'hot.epw', 40), _epw(tmp_path, 'mild.epw', 36)
    monkeypatch.chdir(tmp_path)
    with pytest.warns(DesignDaysWarning) as caught:
        run_ep(confirm=False, backend=backend)
    [warning] = caught
    assert ('- a (2 IDFs), whose hottest design day has 35.0 °C: hot.epw (40.0 °C)\n- b, whose' in str(warning.message)
            and 'not of accim' not in str(warning.message))
    assert warning.filename == __file__  # The line of the user


@needs_idd
def test_add_accis_warns_of_the_weather_file_that_it_gets(tmp_path, monkeypatch, capsys):
    from accim.sim.accis import AddAccis

    shutil.copy(TEST_MODEL, tmp_path / 'model.idf')
    epw = _epw(tmp_path, 'hot.epw', 45)
    monkeypatch.chdir(tmp_path)

    def add(hvac_mode):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            AddAccis(script_type='vrf_mm', supply_air_temp_input_method='temperature difference',
                     output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                     energyplus_version='25.1', setpoint_type='temperature', comfort_standard=[1], category=[2],
                     comfort_mode=[3], hvac_mode=hvac_mode, epw=epw, confirm=False, verbose=False)
        return [str(w.message) for w in caught if w.category is DesignDaysWarning]

    assert add([1]) == []  # Natural ventilation
    [message] = add([1, 2])
    assert '- model, whose hottest design day has 38.2 °C: hot.epw (45.0 °C)' in message
