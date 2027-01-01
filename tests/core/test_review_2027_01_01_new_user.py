"""The messages for the mistakes of a new user, who has the documentation only: each one names the argument and what is
wrong in it.

Review of 2027-01-01; nothing is simulated.
"""
import shutil
import warnings
from pathlib import Path

import numpy as np
import pytest

from accim.energyplus import find_energyplus
from accim.run import run_ep
from accim.run._simulations import number_of_processes
from accim.run.run import _warn_nothing_to_simulate
from accim.sim import apmv
from accim.sim.accis import _path_of_epw, load_idf
from accim.sim.arguments import to_day_of_year
from accim.sim.ems.drift_limiter import check_drift_arguments
from accim.sim.generation import GenerationArguments
from accim.sim.preview import read_epw_dry_bulb

SAMPLE_IDF = (Path(__file__).resolve().parents[2] / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')


@pytest.fixture
def building(tmp_path):
    """The sample model, read by eppy."""
    if find_energyplus('25.1', required=False) is None or not SAMPLE_IDF.exists():
        pytest.skip('needs EnergyPlus 25.1 (its IDD) and the sample IDFs of the repository')
    return load_idf(shutil.copy(SAMPLE_IDF, tmp_path / 'TestModel.idf'))


@pytest.mark.parametrize('name', ['ventilation_setpoint_offset', 'min_outdoor_temp_offset', 'max_wind_speed'])
@pytest.mark.parametrize('value', ['0,5', [1, '7 K'], [None]])
def test_the_lists_of_numbers_name_their_argument(name, value):
    """It was "could not convert string to float: '7 K'", without the argument."""
    with pytest.raises(ValueError, match=f'^{name} must be a number, or a list of numbers, not '):
        GenerationArguments(comfort_standard=[1], category=[2], comfort_mode=[3], hvac_mode=[2], **{name: value})


@pytest.mark.parametrize('name', ['ventilation_setpoint_offset', 'min_outdoor_temp_offset', 'max_wind_speed'])
def test_the_values_of_the_lists_of_numbers(name):
    arguments = GenerationArguments(comfort_standard=[1], category=[2], comfort_mode=[3], hvac_mode=[2],
                                    **{name: ['2', 2.0, 3]})
    assert getattr(arguments, name) == [2.0, 3.0]


@pytest.mark.parametrize('text', ['', 'A text\nwith another extension\n', 'A text without commas\n' * 30])
def test_a_file_that_is_not_an_epw(text, tmp_path):
    """It was the error of pandas: 'No columns to parse from file'."""
    path = tmp_path / 'Notes.epw'
    path.write_text(text, encoding='utf-8')
    with pytest.raises(ValueError, match=r'Notes\.epw is not a weather file \(EPW\)'):
        read_epw_dry_bulb(path)


def test_the_argument_epw_is_the_path_of_a_file(tmp_path, monkeypatch):
    """It was "epw must be the path of a weather file (EPW), not 'Sevilla.epw'", which is one, but does not exist."""
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match=r"there is no file 'Sevilla\.epw' \(the working folder is "):
        _path_of_epw('Sevilla.epw')
    with pytest.raises(ValueError, match=r"must be the path of a weather file \(EPW\), not \['Seville\.epw'\]"):
        _path_of_epw(['Seville.epw'])
    (tmp_path / 'Seville.epw').write_text('', encoding='utf-8')
    assert _path_of_epw('Seville.epw') == str(tmp_path / 'Seville.epw')


@pytest.mark.parametrize('value', [np.int64(121), np.int32(121), np.float64(121), 121.0, '121', '01/05'])
def test_the_days_of_the_year(value):
    """An integer of numpy was "must be a date in dd/mm format or a day of the year, not np.int64(121)"."""
    day = to_day_of_year(value, 'cooling_season_start')
    assert day == 121 and type(day) is int


@pytest.mark.parametrize('value', ['31/02', '2027-05-01', [121], 121.5, float('nan'), float('inf'), None, True])
def test_the_days_that_cannot_be(value):
    with pytest.raises(ValueError, match='^cooling_season_start must be a date in dd/mm format or a day of the year'):
        to_day_of_year(value, 'cooling_season_start')


@pytest.mark.parametrize('arguments, message', [
    (dict(cooling_season_start='31/02'), 'cooling_season_start must be a date in dd/mm format or a day of the year, '
                                         "not '31/02'"),
    (dict(cooling_season_end='2027-10-01'), 'cooling_season_end must be a date in dd/mm format'),
    (dict(cooling_season_end=400), 'cooling_season_end must be between 1 and 366'),
])
def test_the_days_of_the_setpoints_of_the_pmv(building, arguments, message):
    """They were "day 31 must be in range 1..28 for month 2 in year 2007" and "invalid literal for int()"; and 400, a
    cooling season without an end."""
    before = building.idfstr()
    with pytest.raises(ValueError, match=message):
        apmv.apply_apmv_setpoints(building, verbose=False, **arguments)
    assert building.idfstr() == before


@pytest.mark.parametrize('arguments, message', [
    (dict(air_velocity='0,1'), r"^air_velocity must be a number, not '0,1'\.$"),
    (dict(activity_level=[120]), r'^activity_level must be a number, not \[120\]\.$'),
    (dict(work_efficiency='none'), r"^work_efficiency must be a number, not 'none'\.$"),
    (dict(clothing_insulation='dynamic'), r"not 'dynamic' \(its only text is 'dynamic_ashrae55'\)\.$"),
    (dict(air_velocity={'Block1:Zone1': '0.1 m/s'}), r"^air_velocity must be a number \(zone 'Block1:Zone1'\), not"),
])
def test_the_inputs_of_the_occupants_that_are_not_numbers(building, arguments, message):
    """They were written in the schedules, with which EnergyPlus stops."""
    before = building.idfstr()
    with pytest.raises(ValueError, match=message):
        apmv.set_pmv_input_parameters(building, verbose=False, **arguments)
    assert building.idfstr() == before


def test_the_inputs_of_the_occupants_that_are_numbers_in_a_text(building):
    apmv.set_pmv_input_parameters(building, air_velocity='0.2', clothing_insulation=' Dynamic_ASHRAE55 ', verbose=False)
    people = building.idfobjects['People'][0]
    assert 'Until: 24:00,0.2' in building.getobject('Schedule:Compact',
                                                    people.Air_Velocity_Schedule_Name).fieldvalues
    assert people.Clothing_Insulation_Calculation_Method == 'DynamicClothingModelASHRAE55'


def test_the_keys_that_are_not_zones(building):
    """It was "Keys dropped from clo: ['summer', 'winter']"."""
    with pytest.warns(UserWarning, match='These keys of clothing_insulation are not zones of the model') as caught:
        apmv.set_pmv_input_parameters(building, clothing_insulation={'summer': 0.5, 'winter': 1}, verbose=False)
    [message] = [str(w.message) for w in caught if 'are not zones' in str(w.message)]
    for name in ('summer', 'Block1:Zone1', 'heating_season'):
        assert name in message
    with pytest.warns(UserWarning, match=r'These keys of work_efficiency .*\]\.$'):
        apmv.set_pmv_input_parameters(building, work_efficiency={'Zone 1': 0}, verbose=False)


@pytest.mark.parametrize('schedule, message', [
    ('Office hours', "^vrf_availability_schedule 'Office hours' is not a schedule of the model TestModel.idf: give "),
    ('0,1', "^vrf_availability_schedule '0,1' is not a schedule of the model"),
    (1, '^vrf_availability_schedule must be the name of a schedule, not 1'),
])
def test_the_availability_schedule_of_the_vrf_systems(building, schedule, message):
    """It was written in the model, with which EnergyPlus stops: "Availability Schedule Name = OFFICE HOURS, item not
    found"."""
    with pytest.raises(ValueError, match=message):
        apmv.add_vrf_system(building, vrf_availability_schedule=schedule, verbose=False)
    assert not building.idfobjects['AirConditioner:VariableRefrigerantFlow']


@pytest.mark.parametrize('schedule', ['On 24/7', 'ON', 'office hours'])
def test_the_schedules_that_the_vrf_systems_can_have(building, schedule):
    building.newidfobject('Schedule:Constant', Name='Office Hours', Hourly_Value=1)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.add_vrf_system(building, vrf_availability_schedule=schedule, verbose=False)
    units = building.idfobjects['AirConditioner:VariableRefrigerantFlow']
    assert {unit.Availability_Schedule_Name for unit in units} == {schedule}


def test_the_mode_of_the_limiter_of_the_drift():
    """A list was a TypeError: unhashable type."""
    with pytest.raises(ValueError, match=r"drift_mode must be None, 'rate' or 'window', not \['rate'\]"):
        check_drift_arguments(drift_mode=['rate'])


@pytest.mark.parametrize('processes', ['2', 2.5, None, True, float('nan')])
def test_the_number_of_processes(processes):
    """It was "'>=' not supported between instances of 'str' and 'int'"."""
    with pytest.raises(ValueError, match='^processes must be an integer: the number of simulations that run at the'):
        number_of_processes(processes)


def test_the_numbers_of_processes_of_numpy():
    assert [number_of_processes(number) for number in (np.int64(3), 2.0, 0)] == [3, 2, 0]


def test_run_ep_without_simulations(tmp_path, monkeypatch):
    """It printed that the number of simulations was 0, and ended."""
    monkeypatch.chdir(tmp_path)
    with pytest.warns(UserWarning, match=r'nothing to simulate in the working folder, .*: it has no IDF file '
                                         r'\(\.idf\), and it has no weather file \(\.epw\)\.$') as caught:
        assert run_ep(confirm=True) is None
    assert [Path(w.filename).name for w in caught if 'nothing to simulate' in str(w.message)] == [Path(__file__).name]
    (tmp_path / 'Seville.epw').write_text('', encoding='utf-8')
    (tmp_path / 'Office.idf').write_text('', encoding='utf-8')
    with pytest.warns(UserWarning, match=r"none of its IDFs is an output IDF of accim, with '\[' in its name "
                                         r"\(\['Office\.idf'\]\): only_accim_idfs=False simulates them all\.$"):
        run_ep(confirm=True)


def test_run_ep_without_weather_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.warns(UserWarning, match=r'nothing to simulate in the working folder, .*: it has no weather file'):
        _warn_nothing_to_simulate(['Office[CS_1.idf'], [])
