"""Tests for the names of the occupied zones and of the windows in the EMS objects of accim.

accim names the EMS objects of each occupied zone after it ('<zone>_OpT'...). Before, a model with an occupied zone
whose name begins with a digit ('1stBlock:Zone1') got its output IDFs, and EnergyPlus ended before simulating them
("EnergyManagementSystem:Sensor="1STBLOCK_ZONE1_OPT", Invalid variable name entered"); and two zones whose names
differ only in characters that the EMS does not accept ('Zone 1' and 'Zone_1') shared their EMS objects. The names must
begin with a letter: with '_' ('(B)lock1:Zone1', 'Área1:Zone1'), EnergyPlus ends too ("EMS ParseExpression").
"""
import shutil
import subprocess
import warnings
from pathlib import Path

import pytest

from accim.energyplus import find_energyplus
from accim.sim import accis

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
ARGUMENTS = dict(supply_air_temp_input_method='temperature difference', output_type='standard',
                 output_frequencies=['hourly'], keep_existing_outputs=False, energyplus_version='auto',
                 setpoint_type='temperature', comfort_standard=[1], category=[2], comfort_mode=[3], confirm=True,
                 verbose=False)

pytestmark = pytest.mark.skipif(find_energyplus('25.1', required=False) is None or not SAMPLE_IDF.exists(),
                                reason='needs EnergyPlus 25.1 and the sample IDF of the repository')


def _model(tmp_path, monkeypatch, replacements):
    text = SAMPLE_IDF.read_bytes().decode('latin-1')
    for old, new in replacements:
        assert old in text
        text = text.replace(old, new)
    (tmp_path / 'Model.idf').write_bytes(text.encode('latin-1'))
    monkeypatch.chdir(tmp_path)


def _add_accis(script_type='vrf_ac', **arguments):
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        accis.AddAccis(script_type=script_type, **ARGUMENTS, **arguments)


@pytest.mark.parametrize('zone, ems_name', [('1stBlock:Zone1', '1stBlock_Zone1'), ('_Block1:Zone1', '_Block1_Zone1'),
                                            ('(B)lock1:Zone1', '_B_lock1_Zone1'),
                                            # 'Área1:Zone1' in UTF-8, as the model has its bytes
                                            ('Área1:Zone1'.encode().decode('latin-1'), '__rea1_Zone1')])
def test_an_occupied_zone_whose_ems_name_does_not_begin_with_a_letter_is_an_error(tmp_path, monkeypatch, zone, ems_name):
    _model(tmp_path, monkeypatch, [('Block1:Zone1', zone)])

    with pytest.raises(ValueError, match=rf"The EMS names of some occupied zones of the model Model do not begin with a "
                                         rf"letter \(without accents\): '{ems_name}', from the zone '.*:Zone1'\."):
        _add_accis()

    # No output IDF is left for EnergyPlus to refuse
    assert not list(tmp_path.glob('Model[[]*.idf'))


def test_two_zones_with_the_same_name_in_the_ems_are_an_error(tmp_path, monkeypatch):
    # 'Block1:Zone1' and 'Block1 Zone1' are both 'Block1_Zone1' in the EMS objects
    _model(tmp_path, monkeypatch, [('Block1:Zone2', 'Block1 Zone1')])

    with pytest.raises(ValueError, match="would have the same name in the EMS objects of accim "
                                         r"\('Block1_Zone1'"):
        _add_accis()


MIXED_MODE = dict(hvac_mode=[2], ventilation_control=[0], ventilation_setpoint_offset=[0],
                  min_outdoor_temp_offset=[50], max_wind_speed=[50])


def test_the_names_of_the_sample_model_are_accepted(tmp_path, monkeypatch):
    _model(tmp_path, monkeypatch, [])

    # In mixed mode, with the windows of the zones too
    _add_accis('vrf_mm', **MIXED_MODE)

    assert len(list(tmp_path.glob('Model[[]*.idf'))) == 1


def test_a_window_whose_name_begins_with_a_digit_is_an_error(tmp_path, monkeypatch):
    # The windows are named after their zones in the sample model: only the names of the surfaces change here
    _model(tmp_path, monkeypatch, [('Block1:Zone1_Wall', '1Block:Zone1_Wall')])

    with pytest.raises(ValueError, match=r"The EMS name '1Block_Zone1_Wall_\w+', from the window or door "
                                         r"'1Block:Zone1_Wall_\w+' of the model Model, does not begin with a letter"):
        _add_accis('vrf_mm', **MIXED_MODE)


def test_the_error_names_the_space_that_gives_the_ems_name():
    from accim.sim.model import AccimModel
    from accim.sim.targets import Target

    model = AccimModel.__new__(AccimModel)
    model.name, model._names_begin_with_zone = 'Model', True
    model.targets = [Target('1_Floor Occupants', '1_Floor_Occupants', '1_Floor Occupants', 'Floor_1_Zone',
                            '1_Floor Occupants', 'People Occupant Count', ('1_Floor Occupants',), ('Occupants',))]
    model.ems_zones, model.ems_names = ['Floor_1_Zone'], ['1_Floor_Occupants']
    with pytest.raises(ValueError, match=r"'1_Floor_Occupants', from the space and the People object '1_Floor Occupants', "
                                         r"in the zone 'Floor_1_Zone'.*beginning with 'Z1_Floor'"):
        model._check_ems_names()


# EnergyPlus ------------------------------------------------------------------------------------------------------------

def _simulate(idf, folder):
    """Simulate a model on one day of July and return the text of its .err file."""
    period = idf.idfobjects['RunPeriod'][0]
    period.Begin_Month, period.Begin_Day_of_Month, period.End_Month, period.End_Day_of_Month = 7, 15, 7, 15
    with accis.units_from_table():
        idf.saveas(str(folder / 'accis.idf'))
    result = subprocess.run([str(find_energyplus('25.1') / 'energyplus.exe'), '-d', str(folder / 'out'), '-w',
                             str(REPO / 'Seville_Present.epw'), str(folder / 'accis.idf')], capture_output=True,
                            text=True, stdin=subprocess.DEVNULL)
    errors = (folder / 'out' / 'eplusout.err').read_text(errors='replace')
    assert result.returncode == 0, errors[-3000:]
    return errors


def test_the_setpoints_based_on_the_pmv_accept_a_zone_whose_name_begins_with_a_digit(tmp_path, monkeypatch):
    # Their EMS names end with that of the zone ('PMV_1Block_Zone1')
    from accim.sim import apmv

    _model(tmp_path, monkeypatch, [('Block1:Zone1', '1Block:Zone1')])
    idf = accis.load_idf(tmp_path / 'Model.idf')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.add_vrf_system(idf, verbose=False)
        apmv.apply_apmv_setpoints(idf, verbose=False)
    assert 'EMS' not in ''.join(line for line in _simulate(idf, tmp_path).splitlines() if '** Severe' in line)


def test_the_sensors_of_the_zones_without_occupants_have_valid_names(tmp_path):
    # The building averages of the existing HVAC systems read a sensor of each zone with a thermostat
    example = find_energyplus('25.1') / 'ExampleFiles' / '5ZoneAirCooled.idf'
    if not example.exists():
        pytest.skip('needs the example files of EnergyPlus 25.1')
    shutil.copy(example, tmp_path / 'model.idf')
    # A zone without occupants whose name begins with a digit, and another whose name has a '-'
    text = (tmp_path / 'model.idf').read_text(errors='replace').replace('SPACE4-1', '4SPACE-1')
    (tmp_path / 'model.idf').write_text(text)
    idf = accis.load_idf(tmp_path / 'model.idf')
    for people in list(idf.idfobjects['People']):
        if 'SPACE5-1' in str(people.fieldvalues) or '4SPACE-1' in str(people.fieldvalues):
            idf.removeidfobject(people)
    # The name that the sensor of SPACE5-1 would have
    idf.newidfobject('EnergyManagementSystem:Sensor', Name='SPACE5_1_OpT',
                     OutputVariable_or_OutputMeter_Index_Key_Name='SPACE1-1',
                     OutputVariable_or_OutputMeter_Name='Zone Mean Air Temperature')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        accis.add_accis_to_idf(idf, script_type='ex_ac', output_type='standard', output_frequencies=['hourly'],
                               keep_existing_outputs=False, setpoint_type='temperature', verbose=False,
                               add_building_averages=True)
        accis.modify_accis(idf, comfort_standard=1, category=2, comfort_mode=3)

    sensors = {(s.OutputVariable_or_OutputMeter_Index_Key_Name.upper(), s.OutputVariable_or_OutputMeter_Name): s.Name
               for s in idf.idfobjects['EnergyManagementSystem:Sensor']}
    assert sensors['SPACE5-1', 'Zone Operative Temperature'] == 'SPACE5_1_OpT_2'
    assert sensors['4SPACE-1', 'Zone Operative Temperature'] == 'Z4SPACE_1_OpT'
    _simulate(idf, tmp_path)
