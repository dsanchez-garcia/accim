"""Tests for the HVAC objects of the model that the VRF systems of accim remove (finding ROB-16 of the review of
2026-12-22): a warning names those of the zones that get no VRF system, and those that other objects still name; and
for the control type schedule of the Fanger thermostats, which only the models of DesignBuilder have."""
import os
import shutil
import subprocess
import warnings
from pathlib import Path

import pytest

from accim.energyplus import idd_path
from accim.sim.accis import add_accis_to_idf, load_idf, units_from_table

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
EPW = REPO / 'Seville_Present.epw'
ENERGYPLUS = Path(idd_path('25.1')).parent
SCHEDULE = 'Zone Comfort Control Type Sched'
ARGS = dict(script_type='vrf_ac', supply_air_temp_input_method='temperature difference', output_type='simplified',
            output_frequencies=['hourly'], keep_existing_outputs=False, verbose=False)

pytestmark = pytest.mark.skipif(not ((ENERGYPLUS / 'Energy+.idd').exists() and SAMPLE_IDF.exists()),
                                reason='needs EnergyPlus 25.1 and the sample IDF of the repository')


@pytest.fixture
def idf(tmp_path):
    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    return load_idf(tmp_path / 'model.idf')


def _messages(idf, **kwargs):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        add_accis_to_idf(idf, **{**ARGS, 'setpoint_type': 'temperature', **kwargs})
    return [str(w.message) for w in caught if 'The VRF systems of accim replace' in str(w.message)]


def _without_occupants(idf, zone):
    for people in list(idf.idfobjects['People']):
        if zone in str(people.fieldvalues):
            idf.removeidfobject(people)


def test_no_warning_if_all_the_zones_get_a_vrf_system(idf):
    assert _messages(idf) == []


def test_a_warning_names_the_objects_of_the_zones_without_a_vrf_system(idf):
    _without_occupants(idf, 'Block1:Zone2')
    [message] = _messages(idf)
    assert 'Block1:Zone2 (' in message and 'Block1:Zone1' not in message
    assert "ZoneHVAC:EquipmentConnections 'Block1:Zone2'" in message
    assert "script_type 'ex_ac' or 'ex_mm'" in message


def test_the_zones_of_a_zone_list_are_named(idf):
    _without_occupants(idf, 'Block1:Zone2')
    for object_type in ('ZoneHVAC:EquipmentConnections', 'ZoneControl:Thermostat', 'Sizing:Zone'):
        idf.removeallidfobjects(object_type)
    idf.newidfobject('ZoneList', Name='Both', Zone_1_Name='Block1:Zone1', Zone_2_Name='Block1:Zone2')
    idf.newidfobject('ZoneControl:Thermostat', Name='The thermostat', Zone_or_ZoneList_Name='Both')
    [message] = _messages(idf)
    assert "Block1:Zone2 (ZoneControl:Thermostat 'The thermostat')" in message


def test_a_warning_names_the_objects_that_other_objects_still_name(idf):
    # (what the equipment of the zones names goes with it: test_zone_systems.py)
    idf.newidfobject('Fan:ConstantVolume', Name='My fan')
    idf.newidfobject('EnergyManagementSystem:Sensor', Name='FanPower', OutputVariable_or_OutputMeter_Index_Key_Name='MY FAN',
                     OutputVariable_or_OutputMeter_Name='Fan Electricity Rate')
    [message] = _messages(idf)
    assert "Fan:ConstantVolume 'MY FAN' (named by EnergyManagementSystem:Sensor 'FanPower')" in message


def test_the_fanger_thermostats_have_their_schedule(idf):
    # The sample model, of DesignBuilder, has it
    _messages(idf, setpoint_type='pmv')
    assert len([s for s in idf.idfobjects['Schedule:Compact'] if s.Name == SCHEDULE]) == 1


def _remove_schedule(idf):
    [schedule] = [s for s in idf.idfobjects['Schedule:Compact'] if s.Name == SCHEDULE]
    idf.removeidfobject(schedule)


def test_a_schedule_of_another_type_is_kept(idf):
    _remove_schedule(idf)
    idf.newidfobject('Schedule:Constant', Name=SCHEDULE.upper(), Hourly_Value=4)
    _messages(idf, setpoint_type='pmv')
    assert not [s for s in idf.idfobjects['Schedule:Compact'] if s.Name == SCHEDULE]


@pytest.mark.skipif(not EPW.exists(), reason='needs the weather file of the repository')
def test_a_model_without_the_schedule_runs_with_the_fanger_thermostats(idf, tmp_path):
    _remove_schedule(idf)
    _messages(idf, setpoint_type='pmv')
    run_period = idf.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 7, 15
    run_period.End_Month, run_period.End_Day_of_Month = 7, 15
    with units_from_table():
        idf.saveas(str(tmp_path / 'pmv.idf'))
    result = subprocess.run([str(ENERGYPLUS / ('energyplus.exe' if os.name == 'nt' else 'energyplus')), '-d', str(tmp_path / 'out'), '-w', str(EPW),
                             str(tmp_path / 'pmv.idf')], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    errors = (tmp_path / 'out' / 'eplusout.err').read_text(errors='replace')
    assert result.returncode == 0, errors[-3000:]
    assert SCHEDULE.upper() not in errors.upper()
