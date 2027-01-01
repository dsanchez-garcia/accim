"""Tests for the floor area and the air volume of the zones: the EMS outputs of the ACCIS, and
accim.data.postprocessing.zone_geometry, with which Table checks them.

The programs SetGeoVar<zone> of accim 0.5.0 to 1.1.0 divided the internal variables of EnergyPlus by 2, so the
outputs 'Zone Floor Area_<zone>' and 'Zone Air Volume_<zone>' were half the area and half the volume, and the
energy per floor area of Table twice the real one. No test failed because the CSV files of the tests of Table
were simulated before accim 0.5.0, when those outputs added up the 2 timesteps of each hour of the sample model.
"""
import os
import shutil
import subprocess
import warnings
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

import accim.sim.accis
from accim.data.postprocessing import zone_geometry
from accim.data.postprocessing.main import Table
from accim.data.postprocessing.zone_geometry import (
    AIR_VOLUME, FLOOR_AREA, GeometryCheck, IdfGeometry, accis_geometry_of_idf, add_missing_geometry, check_geometry_outputs,
    correct_geometry_outputs, geometry_columns, geometry_warning, read_zone_information)
from accim.energyplus import find_energyplus
from accim.sim.ems.erl import ErlProgramSet, variables_in_programs
from accim.sim.ems.programs import accis_programs

from . import test_table_columns as table_tests, test_table_pmv_index as pmv_tests

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
EPW = REPO / 'Seville_Present.epw'

EIO = """Program Version,EnergyPlus, Version 25.1.0-68a4a7c774, YMD=2026.12.22 18:40
! <Zone Information>,Zone Name,North Axis {deg},Origin X-Coordinate {m},Origin Y-Coordinate {m},Origin Z-Coordinate {m},Centroid X-Coordinate {m},Centroid Y-Coordinate {m},Centroid Z-Coordinate {m},Type,Zone Multiplier,Zone List Multiplier,Minimum X {m},Maximum X {m},Minimum Y {m},Maximum Y {m},Minimum Z {m},Maximum Z {m},Ceiling Height {m},Volume {m3},Zone Inside Convection Algorithm {Simple-Detailed-CeilingDiffuser-TrombeWall},Zone Outside Convection Algorithm {Simple-Detailed-Tarp-MoWitt-DOE-2-BLAST},Floor Area {m2},Exterior Gross Wall Area {m2},Exterior Net Wall Area {m2},Exterior Window Area {m2}, Number of Surfaces, Number of SubSurfaces, Number of Shading SubSurfaces,  Part of Total Building Area
 Zone Information, BLOCK1:ZONE2,0.0,0.00,0.00,0.00,-1.64,-0.86,1.75,1,1,1,-5.30,2.01,-3.76,2.04,0.00,3.50,3.50,126.71,TARP,DOE-2,36.20,71.48,51.42,18.65,6,3,0,Yes
 Zone Information, BLOCK1:ZONE1,0.0,0.00,0.00,0.00,5.09,-0.86,1.75,1,1,1,2.01,8.16,-3.76,2.04,0.00,3.50,3.50,105.33,TARP,DOE-2,30.10,63.28,45.68,16.32,6,3,0,Yes
! <Zone Internal Gains Nominal>,Zone Name, Floor Area {m2},# Occupants
 Zone Internal Gains Nominal, BLOCK1:ZONE2,36.20,1.0
"""
#: The areas and volumes of the two zones of the eio file above, as EnergyPlus writes them in the CSV file
AREAS = {'BLOCK1_ZONE1': 30.0953, 'BLOCK1_ZONE2': 36.2018}
VOLUMES = {'BLOCK1_ZONE1': 105.3337, 'BLOCK1_ZONE2': 126.7064}


def _idf_text(divisor='', zones=(('BLOCK1_ZONE1', 'Block1:Zone1'), ('BLOCK1_ZONE2', 'Block1:Zone2')),
              data_type='Averaged'):
    """The objects of the ACCIS of an IDF that the check reads, as eppy writes them."""
    objects = ['Version,\n    25.1;                     !- Version Identifier\n']
    for suffix, zone in zones:
        objects.append(
            'ENERGYMANAGEMENTSYSTEM:PROGRAM,\n'
            f'    SetGeoVar{suffix},    !- Name\n'
            f'    set ZoneFloorArea_{suffix} = ZFA_{suffix}{divisor},    !- Program Line 1\n'
            f'    set ZoneAirVolume_{suffix} = ZAV_{suffix}{divisor};    !- Program Line 2\n')
        objects.append(
            'ENERGYMANAGEMENTSYSTEM:INTERNALVARIABLE,\n'
            f'    ZFA_{suffix},         !- Name\n'
            f'    {zone},             !- Internal Data Index Key Name\n'
            '    Zone Floor Area;          !- Internal Data Type\n')
        objects.append(
            'ENERGYMANAGEMENTSYSTEM:OUTPUTVARIABLE,\n'
            f'    Zone Floor Area_{suffix},    !- Name\n'
            f'    ZoneFloorArea_{suffix},    !- EMS Variable Name\n'
            f'    {data_type},                 !- Type of Data in Variable\n'
            '    ZoneTimestep;             !- Update Frequency\n')
    return '\n'.join(objects)


def _values(factor=1.0, frequency='Hourly'):
    values = {f'EMS:{FLOOR_AREA}_{suffix} [m2]({frequency})': area * factor for suffix, area in AREAS.items()}
    values.update({f'EMS:{AIR_VOLUME}_{suffix} [m3]({frequency})': volume * factor
                   for suffix, volume in VOLUMES.items()})
    return values


# The EMS programs ------------------------------------------------------------------------------------------------

def test_the_programs_report_the_internal_variables_of_energyplus_as_they_are():
    model = SimpleNamespace(ems_names=['Zone1'], ems_zones=['Zone1'], is_mixed_mode=False, windows=[],
                            window_zones=[])
    programs = dict(accis_programs(model))
    assert list(programs['SetGeoVarZone1']) == ['set ZoneFloorArea_Zone1 = ZFA_Zone1',
                                                'set ZoneAirVolume_Zone1 = ZAV_Zone1']

    erl = ErlProgramSet(programs, global_variables=set().union(*variables_in_programs(programs).values()))
    erl.set('ZFA_Zone1', 30.0953)
    erl.set('ZAV_Zone1', 105.3337)
    erl.run('SetGeoVarZone1')

    assert erl.get('ZoneFloorArea_Zone1') == 30.0953
    assert erl.get('ZoneAirVolume_Zone1') == 105.3337


# The eio file ----------------------------------------------------------------------------------------------------

def test_the_zone_information_of_an_eio_file(tmp_path):
    (tmp_path / 'run.eio').write_text(EIO, encoding='latin-1')

    information = read_zone_information(tmp_path / 'run.eio')

    assert list(information.index) == ['BLOCK1:ZONE2', 'BLOCK1:ZONE1']
    assert information['Floor Area {m2}'].tolist() == [36.20, 30.10]
    assert information['Volume {m3}'].tolist() == [126.71, 105.33]
    assert information['Zone Multiplier'].tolist() == [1, 1]
    # The columns that are not numbers stay as text
    assert information['Part of Total Building Area'].tolist() == ['Yes', 'Yes']


def test_an_eio_file_without_the_table_gives_an_empty_table(tmp_path):
    (tmp_path / 'run.eio').write_text('Program Version,EnergyPlus, Version 25.1.0\n', encoding='latin-1')

    assert read_zone_information(tmp_path / 'run.eio').empty


# The IDF ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('divisor, halved', [('/2', True), (' / 2', True), ('/2.0', True), ('', False)])
def test_the_programs_of_an_idf_say_whether_the_outputs_are_halved(tmp_path, divisor, halved):
    (tmp_path / 'model.idf').write_text(_idf_text(divisor), encoding='latin-1')

    found, zones, data_type = accis_geometry_of_idf(tmp_path / 'model.idf')

    assert found is halved
    assert data_type == 'AVERAGED'
    assert zones == {'BLOCK1_ZONE1': 'BLOCK1:ZONE1', 'BLOCK1_ZONE2': 'BLOCK1:ZONE2'}


def test_an_idf_without_the_programs_says_nothing(tmp_path):
    (tmp_path / 'model.idf').write_text('Version,\n    25.1;\n\nZone,\n    Salón;\n', encoding='utf-8')

    assert accis_geometry_of_idf(tmp_path / 'model.idf') == IdfGeometry(None, {}, None)


@pytest.mark.parametrize('encoding', ['utf-8', 'latin-1'])
def test_the_idf_is_read_in_utf8_or_latin1(tmp_path, encoding):
    text = _idf_text('/2', zones=[('Sal_n', 'Salón')])
    (tmp_path / 'model.idf').write_bytes(text.encode(encoding))

    assert accis_geometry_of_idf(tmp_path / 'model.idf') == (True, {'SAL_N': 'SALÓN'}, 'AVERAGED')


# The columns -----------------------------------------------------------------------------------------------------

def test_the_columns_of_the_area_and_the_volume():
    columns = ['Date/Time', 'EMS:Zone Floor Area_BLOCK1_ZONE1 [m2](Hourly)', 'EMS:Zone Air Volume_Space_1_People [M3](TimeStep) ',
               'EMS:Zone Floor Area_BLOCK1_ZONE1 [m2](Hourly:ON)', 'BLOCK1:ZONE1:Zone Operative Temperature [C](Hourly)',
               'EMS:Comfortable Hours_No Applicability_BLOCK1_ZONE1 [H](Hourly)']

    assert geometry_columns(columns) == {
        columns[1]: (FLOOR_AREA, 'BLOCK1_ZONE1'),
        columns[2]: (AIR_VOLUME, 'SPACE_1_PEOPLE'),
        columns[3]: (FLOOR_AREA, 'BLOCK1_ZONE1'),
    }


# The check -------------------------------------------------------------------------------------------------------

CSV = 'Model[CS_INT EN16798[CA_3[CM_3[HM_0[VC_X[VO_X[MT_X[MW_X[AT_0.1[NS_X[Seville.csv'


def test_the_outputs_of_the_eio_file_are_right(tmp_path):
    (tmp_path / CSV.replace('.csv', '.eio')).write_text(EIO, encoding='latin-1')

    check = check_geometry_outputs(tmp_path / CSV, _values())

    assert check == GeometryCheck(str(tmp_path / CSV), 1.0, 'eio')
    assert not check.halved


def test_half_the_values_of_the_eio_file_are_halved_outputs(tmp_path):
    (tmp_path / CSV.replace('.csv', '.eio')).write_text(EIO, encoding='latin-1')

    check = check_geometry_outputs(tmp_path / CSV, _values(0.5))

    assert (check.factor, check.evidence, check.differences) == (2.0, 'eio', ())
    assert check.halved


def test_the_eio_file_is_believed_before_the_idf(tmp_path):
    # An IDF of this version (no division) whose simulation was run before, with halved outputs in its files
    (tmp_path / CSV.replace('.csv', '.eio')).write_text(EIO, encoding='latin-1')
    (tmp_path / (CSV.rsplit('[', 1)[0] + '.idf')).write_text(_idf_text(''), encoding='latin-1')

    assert check_geometry_outputs(tmp_path / CSV, _values(0.5)).factor == 2.0


def test_the_zone_of_an_output_is_that_of_its_suffix_in_the_idf(tmp_path):
    # The suffix of a zone named after its space and its occupants is not the name of the zone
    (tmp_path / CSV.replace('.csv', '.eio')).write_text(EIO, encoding='latin-1')
    (tmp_path / (CSV.rsplit('[', 1)[0] + '.idf')).write_text(
        _idf_text('/2', zones=[('Space_1_People', 'Block1:Zone1')]), encoding='latin-1')
    values = {'EMS:Zone Floor Area_Space_1_People [m2](Hourly)': 15.04765}

    check = check_geometry_outputs(tmp_path / CSV, values)

    assert (check.factor, check.evidence) == (2.0, 'eio')


@pytest.mark.parametrize('idf_name', [CSV.rsplit('[', 1)[0] + '.idf', CSV.replace('.csv', '.idf')])
@pytest.mark.parametrize('divisor, factor', [('/2', 2.0), ('', 1.0)])
def test_without_an_eio_file_the_idf_decides(tmp_path, idf_name, divisor, factor):
    (tmp_path / idf_name).write_text(_idf_text(divisor), encoding='latin-1')

    check = check_geometry_outputs(tmp_path / CSV, _values(0.5 if divisor else 1.0))

    assert (check.factor, check.evidence) == (factor, 'idf')


def test_the_outputs_that_add_up_the_timesteps_are_not_halved_on_the_word_of_the_idf(tmp_path):
    # accim 0.3.0 to 0.4.1: the programs divide by 2 and the outputs add up the 2 timesteps of each hour, so the hourly
    # CSV file has the whole area
    (tmp_path / (CSV.rsplit('[', 1)[0] + '.idf')).write_text(_idf_text('/2', data_type='Summed'), encoding='latin-1')

    check = check_geometry_outputs(tmp_path / CSV, _values())

    assert (check.factor, check.evidence) == (1.0, 'none')
    assert 'add up the timesteps' in check.not_checked


def test_the_outputs_without_a_declaration_are_not_halved_on_the_word_of_the_idf(tmp_path):
    text = _idf_text('/2').replace('ENERGYMANAGEMENTSYSTEM:OUTPUTVARIABLE', 'OTHER')
    (tmp_path / (CSV.rsplit('[', 1)[0] + '.idf')).write_text(text, encoding='latin-1')

    assert check_geometry_outputs(tmp_path / CSV, _values()).factor == 1.0


@pytest.mark.parametrize('divisor', ['', '/2'])
def test_an_idf_modified_after_the_simulation_is_no_evidence(tmp_path, divisor):
    # The model was generated again: its programs are not those of the simulation
    idf = tmp_path / (CSV.rsplit('[', 1)[0] + '.idf')
    (tmp_path / CSV).write_text('Date/Time\n')
    idf.write_text(_idf_text(divisor), encoding='latin-1')
    os.utime(tmp_path / CSV, (1_000_000, 1_000_000))
    os.utime(idf, (1_000_100, 1_000_100))

    check = check_geometry_outputs(tmp_path / CSV, _values(0.5))

    assert (check.factor, check.evidence) == (1.0, 'none')
    assert 'modified after' in check.not_checked
    # Before the simulation, it is
    os.utime(idf, (999_900, 999_900))
    assert check_geometry_outputs(tmp_path / CSV, _values(0.5)).evidence == 'idf'


def test_the_warning_names_the_files_that_could_not_be_checked():
    checks = [GeometryCheck(f'folder/{n}.csv', 1.0, 'none', not_checked='no files') for n in range(4)] \
        + [GeometryCheck('other.csv', 1.0, 'none', not_checked='another reason'), GeometryCheck('ok.csv', 1.0, 'eio')]

    message = geometry_warning(checks)

    assert message.startswith('The floor areas and air volumes of the CSV files of 5 simulation(s) could not be checked')
    assert "'0.csv', '1.csv', '2.csv' and 1 more (no files); 'other.csv' (another reason)" in message
    assert 'accim 0.5.0 to 1.1.0 are half the real ones' in message
    assert 'halved_floor_areas=True' in message and 'halved_floor_areas=False' in message
    # A CSV file without these outputs has nothing to check
    assert geometry_warning([GeometryCheck('pmv.csv', 1.0, 'none')]) is None


def test_an_eio_file_of_other_zones_leaves_the_decision_to_the_idf(tmp_path):
    (tmp_path / CSV.replace('.csv', '.eio')).write_text(EIO.replace('BLOCK1:', 'OTHER:'), encoding='latin-1')
    (tmp_path / (CSV.rsplit('[', 1)[0] + '.idf')).write_text(_idf_text('/2', zones=[]) + _idf_text('/2'),
                                                             encoding='latin-1')

    # The zones of the IDF are not in the eio file, so nothing can be compared with it
    assert check_geometry_outputs(tmp_path / CSV, _values(0.5)).evidence == 'idf'


def test_without_the_files_nothing_is_checked(tmp_path):
    check = check_geometry_outputs(tmp_path / CSV, _values(0.5))

    assert (check.factor, check.evidence, check.differences) == (1.0, 'none', ())
    assert check.not_checked == 'there is no eio file beside it, nor an IDF'
    assert check_geometry_outputs(tmp_path / CSV, {}).not_checked == ''


@pytest.mark.parametrize('halved, factor', [(True, 2.0), (False, 1.0)])
def test_the_argument_is_believed_before_the_files(tmp_path, halved, factor):
    (tmp_path / CSV.replace('.csv', '.eio')).write_text(EIO, encoding='latin-1')

    check = check_geometry_outputs(tmp_path / CSV, _values(), halved=halved)

    assert (check.factor, check.evidence) == (factor, 'argument')


def test_other_values_than_those_of_the_eio_file_are_told_and_left(tmp_path):
    (tmp_path / CSV.replace('.csv', '.eio')).write_text(EIO, encoding='latin-1')
    values = _values()
    column = 'EMS:Zone Floor Area_BLOCK1_ZONE1 [m2](Hourly)'
    values[column] = 44.0

    check = check_geometry_outputs(tmp_path / CSV, values)

    assert (check.factor, check.evidence) == (1.0, 'eio')
    assert check.differences == ((column, 44.0, 30.10),)
    assert 'are neither those of the eio files beside them nor half of them' in geometry_warning([check])


def test_some_halved_and_some_not_are_left(tmp_path):
    (tmp_path / CSV.replace('.csv', '.eio')).write_text(EIO, encoding='latin-1')
    values = _values()
    column = 'EMS:Zone Air Volume_BLOCK1_ZONE2 [m3](Hourly)'
    values[column] /= 2

    check = check_geometry_outputs(tmp_path / CSV, values)

    assert check.factor == 1.0
    assert [name for name, _, _ in check.differences] == [column]


def test_small_zones_are_told_apart_within_the_decimals_of_the_eio_file(tmp_path):
    # A zone of 1.2241 m2, which the eio file writes 1.22
    eio = EIO.replace('36.20,71.48', '1.22,71.48')
    (tmp_path / CSV.replace('.csv', '.eio')).write_text(eio, encoding='latin-1')
    column = 'EMS:Zone Floor Area_BLOCK1_ZONE2 [m2](Hourly)'

    assert check_geometry_outputs(tmp_path / CSV, {column: 1.2241}).factor == 1.0
    assert check_geometry_outputs(tmp_path / CSV, {column: 0.61205}).factor == 2.0


def test_the_columns_of_a_table_are_corrected(tmp_path):
    (tmp_path / CSV.replace('.csv', '.eio')).write_text(EIO, encoding='latin-1')
    table = pd.DataFrame({'Date/Time': [' 01/01  01:00:00', ' 01/01  02:00:00'],
                          **{column: [value, value] for column, value in _values(0.5).items()},
                          'BLOCK1:ZONE1:Zone Operative Temperature [C](Hourly)': [20.0, 21.0]})

    corrected, check = correct_geometry_outputs(table, tmp_path / CSV)

    assert check.halved
    for column, value in _values().items():
        assert corrected[column].tolist() == pytest.approx([value, value])
    assert corrected['BLOCK1:ZONE1:Zone Operative Temperature [C](Hourly)'].tolist() == [20.0, 21.0]
    # The table given is not changed
    assert table['EMS:Zone Floor Area_BLOCK1_ZONE1 [m2](Hourly)'].tolist() == [15.04765, 15.04765]


def test_the_warning_names_the_halved_files():
    checks = [GeometryCheck(f'folder/{n}.csv', 2.0, 'idf') for n in range(5)] + [GeometryCheck('ok.csv', 1.0, 'eio')]

    message = geometry_warning(checks)

    assert message.startswith('The CSV files of 5 simulation(s) hold half the floor area and half the air volume')
    assert "'0.csv', '1.csv', '2.csv' and 2 more" in message
    assert 'accim 0.5.0 to 1.1.0' in message
    # Nothing to tell of the right ones, nor of those that the caller said were halved
    assert geometry_warning([GeometryCheck('ok.csv', 1.0, 'eio'), GeometryCheck('a.csv', 2.0, 'argument')]) is None


# Table -----------------------------------------------------------------------------------------------------------

def _table(tmp_path, monkeypatch, **kwargs):
    arguments = dict(normalised_energy_units=True, level=['block', 'building'], level_agg_func=['sum'])
    arguments.update(kwargs)
    return table_tests._table(tmp_path, monkeypatch, table_tests.DESIGNBUILDER, **arguments)


def _areas(table):
    return [table.df[f'{zone}_Zone Floor Area (m2)'].tolist() for zone in table_tests.DESIGNBUILDER['zone_names']]


def test_table_doubles_the_halved_areas_of_the_models_of_earlier_versions(tmp_path, monkeypatch):
    # The CSV file of the tests of Table has 10 and 20 m2: the halves, as its IDF says
    (tmp_path / (table_tests.CSV_NAME.rsplit('[', 1)[0] + '.idf')).write_text(_idf_text('/2'), encoding='latin-1')

    with pytest.warns(UserWarning, match='hold half the floor area and half the air volume'):
        table = _table(tmp_path, monkeypatch)

    assert _areas(table) == [[20.0, 20.0], [40.0, 40.0]]
    assert table.df['Block1_Total_Zone Floor Area (m2) (summed)'].tolist() == [60.0, 60.0]
    assert table.df['Building_Total_Zone Air Volume (m3) (summed)'].tolist() == [180.0, 180.0]
    assert [(check.factor, check.evidence) for check in table.geometry_checks] == [(2.0, 'idf')]
    # The demand of the two zones, 150 + 200 Wh in the first hour, per m2 of the building
    demand = table.df['Building_Total_Total Energy Demand (Wh/m2) (summed)'].tolist()
    assert demand == pytest.approx([350.0 / 60.0, 800.0 / 60.0])


def test_table_leaves_the_areas_of_the_models_of_this_version(tmp_path, monkeypatch):
    (tmp_path / (table_tests.CSV_NAME.rsplit('[', 1)[0] + '.idf')).write_text(_idf_text(''), encoding='latin-1')

    with warnings.catch_warnings():
        warnings.simplefilter('error')
        table = _table(tmp_path, monkeypatch)

    assert _areas(table) == [[10.0, 10.0], [20.0, 20.0]]
    assert [(check.factor, check.evidence) for check in table.geometry_checks] == [(1.0, 'idf')]


def test_table_tells_that_it_cannot_check_the_areas_without_the_files_of_the_simulation(tmp_path, monkeypatch):
    with pytest.warns(UserWarning, match='could not be checked') as caught:
        table = _table(tmp_path, monkeypatch)
    # Once, with the name of the file
    assert len([w for w in caught if w.category is UserWarning]) == 1
    assert repr(table_tests.CSV_NAME) in str(caught[0].message)

    assert _areas(table) == [[10.0, 10.0], [20.0, 20.0]]
    assert [(check.factor, check.evidence) for check in table.geometry_checks] == [(1.0, 'none')]


def test_table_doubles_the_areas_when_it_is_told_that_they_are_halved(tmp_path, monkeypatch):
    with warnings.catch_warnings():
        # No warning: the caller knows
        warnings.simplefilter('error')
        table = _table(tmp_path, monkeypatch, halved_floor_areas=True)

    assert _areas(table) == [[20.0, 20.0], [40.0, 40.0]]
    assert table.arguments['halved_floor_areas'] is True


def test_table_leaves_the_areas_when_it_is_told_that_they_are_not_halved(tmp_path, monkeypatch):
    (tmp_path / (table_tests.CSV_NAME.rsplit('[', 1)[0] + '.idf')).write_text(_idf_text('/2'), encoding='latin-1')

    with warnings.catch_warnings():
        warnings.simplefilter('error')
        table = _table(tmp_path, monkeypatch, halved_floor_areas=False)

    assert _areas(table) == [[10.0, 10.0], [20.0, 20.0]]


# The concatenated CSV files -----------------------------------------------------------------------------------------

CONCATENATED = 'all[srcfreq-hourly[freq-hourly[frequency_agg_func-sum[standard_outputs-True[CSVconcatenated.csv'


def _model_with_areas(*areas):
    """The model of the tests of Table with the floor areas of its two zones."""
    building = table_tests._model_without_spaces(['Block1:Zone1', 'Block1:Zone2'])['building']
    for zone, area in zip(building.idfobjects['ZONE'], areas):
        zone.Floor_Area = area
    return building


def _written_by_accim_1_1_0(folder):
    """Turn the concatenated CSV file that Table has written into one of accim 1.1.0, which put the column of the
    simulations before those of the dates and of the number of rows."""
    rows = pd.read_csv(folder / CONCATENATED, index_col=0, dtype=str)
    last = ['Source', 'Month/Day', 'Hour', 'Month', 'Day', 'Minute', 'Second', 'count']
    rows[[column for column in rows.columns if column not in last] + last].to_csv(folder / CONCATENATED)


def _read_concatenated(monkeypatch, building, **kwargs):
    monkeypatch.setattr(accim.sim.accis, 'load_idf', lambda idf_path: building)
    return Table(source_concatenated_csv_filepath=CONCATENATED, level=['building'], level_agg_func=['sum'],
                 idf_path='model.idf', **kwargs)


def test_table_doubles_the_halved_areas_of_a_concatenated_csv_file_of_accim_1_1_0(tmp_path, monkeypatch):
    # The CSV file of the tests of Table has 10 and 20 m2, half the areas of the zones of the model. No message said
    # that the energy per floor area of the table was twice the real one
    _table(tmp_path, monkeypatch, concatenated_csv_name='all', halved_floor_areas=False)
    _written_by_accim_1_1_0(tmp_path)

    with pytest.warns(UserWarning) as caught:
        table = _read_concatenated(monkeypatch, _model_with_areas(20.0, 40.0))

    [message] = [str(w.message) for w in caught if w.category is UserWarning]
    assert message.startswith(f'The concatenated CSV file {CONCATENATED!r} has half the floor area and half the air '
                              f'volume of the zones of 1 simulation(s), because accim 1.1.0 or earlier wrote it')
    assert repr(table_tests.CSV_NAME) in message
    assert _areas(table) == [[20.0, 20.0], [40.0, 40.0]]
    assert table.df['Building_Total_Zone Air Volume (m3) (summed)'].tolist() == [180.0, 180.0]
    # The demand of the two zones, 150 + 200 Wh in the first hour, per m2 of the building
    demand = table.df['Building_Total_Total Energy Demand (kWh/m2) (summed)'].tolist()
    assert demand == pytest.approx([0.350 / 60.0, 0.800 / 60.0])
    [check] = table.geometry_checks
    assert (check.factor, check.evidence, os.path.basename(check.csv)) == (2.0, 'model', table_tests.CSV_NAME)


def test_the_concatenated_csv_files_of_this_version_are_not_corrected_twice(tmp_path, monkeypatch):
    # The IDF beside the CSV file has the programs of accim 1.1.0, and Table corrects the areas when it writes the file
    (tmp_path / (table_tests.CSV_NAME.rsplit('[', 1)[0] + '.idf')).write_text(_idf_text('/2'), encoding='latin-1')
    with pytest.warns(UserWarning, match='They are multiplied by 2 here'):
        _table(tmp_path, monkeypatch, concatenated_csv_name='all')

    with warnings.catch_warnings():
        warnings.simplefilter('error')
        table = _read_concatenated(monkeypatch, _model_with_areas(20.0, 40.0))
        # Nor is there a message if the model has no areas to compare: there was one when the file was written
        other = _read_concatenated(monkeypatch, _model_with_areas('', ''))

    assert _areas(table) == _areas(other) == [[20.0, 20.0], [40.0, 40.0]]
    assert [(check.factor, check.evidence) for check in table.geometry_checks] == [(1.0, 'model')]
    assert [(check.factor, check.evidence) for check in other.geometry_checks] == [(1.0, 'none')]


def test_table_tells_that_it_cannot_check_a_concatenated_csv_file_of_accim_1_1_0(tmp_path, monkeypatch):
    _table(tmp_path, monkeypatch, concatenated_csv_name='all', halved_floor_areas=False)
    _written_by_accim_1_1_0(tmp_path)
    # Neither the areas of the file nor twice them
    building = _model_with_areas(33.0, 40.0)

    with pytest.warns(UserWarning, match='could not be checked, and are left as they are') as caught:
        table = _read_concatenated(monkeypatch, building)

    assert 'halved_floor_areas=True' in str(caught[0].message) and CONCATENATED in str(caught[0].message)
    assert _areas(table) == [[10.0, 10.0], [20.0, 20.0]]
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        halved, whole = (_read_concatenated(monkeypatch, building, halved_floor_areas=value) for value in (True, False))
    assert _areas(halved) == [[20.0, 20.0], [40.0, 40.0]] and _areas(whole) == _areas(table)


def test_each_simulation_of_a_concatenated_csv_file_is_checked_with_its_eio_file(tmp_path):
    # Of three simulations, two have an eio file: one with the areas halved in the CSV file, and the other one with them
    # whole (those of a model of this version). The third one is compared with the model
    names = ['halved.csv', 'whole.csv', 'without_eio.csv']
    for name in names[:2]:
        (tmp_path / name.replace('.csv', '.eio')).write_text(EIO, encoding='latin-1')
    df = pd.concat([pd.DataFrame({'Source': [name] * 2, **{c: [v] * 2 for c, v in _values(factor).items()},
                                  'count': [1, 1]}) for name, factor in zip(names, (0.5, 1.0, 0.5))], ignore_index=True)

    corrected, checks = zone_geometry.correct_concatenated_geometry(df, tmp_path / CONCATENATED, lambda: AREAS)

    assert [(check.factor, check.evidence) for check in checks] == [(2.0, 'eio'), (1.0, 'eio'), (2.0, 'model')]
    for column, value in _values().items():
        assert corrected[column].tolist() == pytest.approx([value] * 6)
    # The table given is not changed
    assert df['EMS:Zone Floor Area_BLOCK1_ZONE1 [m2](Hourly)'].tolist()[:2] == [15.04765, 15.04765]


@pytest.mark.parametrize('old, factors, expected', [
    # The CSV file of this version has the areas right: those of a building half as large were multiplied by 2
    (False, {'Model': 1.0, 'Half': 0.5}, {'Model': (1.0, 'model'), 'Half': (1.0, 'none')}),
    # In a file of accim 1.1.0, the halves of a building twice as large are the areas of the model: no message said it
    (True, {'Twice': 1.0, 'Model': 0.5}, {'Twice': (1.0, 'none'), 'Model': (2.0, 'model')}),
    # The simulations of a variant of the building, with the same areas, are corrected as those of the model
    (True, {'Model': 0.5, 'Insulated': 0.5}, {'Model': (2.0, 'model'), 'Insulated': (2.0, 'model')}),
    # If none is of a model with the name of the IDF, all of them are compared with it
    (True, {'A': 0.5, 'B': 0.5}, {'A': (2.0, 'model'), 'B': (2.0, 'model')}),
], ids=['this version', 'accim 1.1.0', 'variant', 'other names'])
def test_the_model_is_not_that_of_another_building_of_a_concatenated_csv_file(tmp_path, old, factors, expected):
    sources = {name: f'{name}[CS_INT EN16798[CA_3[Seville.csv' for name in factors}
    df = pd.concat([pd.DataFrame({**{c: [v] * 2 for c, v in _values(factor).items()}, 'count': [1, 1],
                                  'Source': [sources[name]] * 2}) for name, factor in factors.items()],
                   ignore_index=True)
    if old:
        df = df[['Source', *(column for column in df.columns if column != 'Source')]]

    corrected, checks = zone_geometry.correct_concatenated_geometry(
        df, tmp_path / CONCATENATED, lambda: AREAS, idf_path='folder/Model.idf')

    assert [(check.factor, check.evidence) for check in checks] == list(expected.values())
    for name, factor in factors.items():
        rows = corrected[corrected['Source'] == sources[name]]
        for column, value in _values(factor * expected[name][0]).items():
            assert rows[column].tolist() == pytest.approx([value] * 2)
    warning = geometry_warning(checks, CONCATENATED)
    assert (warning is not None) is old
    if expected.get('Twice'):
        assert ("'Twice[CS_INT EN16798[CA_3[Seville.csv' (there is no eio file with its zones beside it, and the "
                'model of idf_path is of another building)') in warning


def test_table_leaves_the_areas_of_another_building_of_a_concatenated_csv_file(tmp_path, monkeypatch):
    # 10 and 20 m2 in the building of idf_path, and half of them in another one with the same names of zones
    other = table_tests.CSV_NAME.replace('Model[', 'Half[')
    half = {f'EMS:Zone Floor Area_Block1_Zone{zone} [m2](Hourly)': [area] * 2 for zone, area in ((1, 5.0), (2, 10.0))}
    _table(tmp_path, monkeypatch, csv_name=other, extra_columns=half, halved_floor_areas=False)
    _table(tmp_path, monkeypatch, datasets=[table_tests.CSV_NAME, other], concatenated_csv_name='all',
           halved_floor_areas=False)

    with warnings.catch_warnings():
        warnings.simplefilter('error')
        table = _read_concatenated(monkeypatch, _model_with_areas(10.0, 20.0))

    assert _areas(table) == [[10.0, 10.0, 5.0, 5.0], [20.0, 20.0, 10.0, 10.0]]


def test_a_concatenated_csv_file_saved_with_other_separators_is_told(tmp_path, monkeypatch):
    # As a spreadsheet program saves it where the decimals have commas: the error was KeyError: 'count'
    _table(tmp_path, monkeypatch, concatenated_csv_name='all', halved_floor_areas=False)
    text = (tmp_path / CONCATENATED).read_text(encoding='utf-8')
    (tmp_path / CONCATENATED).write_text(text.replace(',', ';').replace('.', ','), encoding='utf-8')

    with pytest.raises(ValueError, match="has no column 'Source' nor 'count'.* separated by commas"):
        _read_concatenated(monkeypatch, _model_with_areas(10.0, 20.0))


# The simulations whose CSV files do not have the outputs ----------------------------------------------------------

#: The zones of the eio file above, by the suffixes of their EMS objects
ZONES = {'Block1_Zone1': 'Block1:Zone1', 'Block1_Zone2': 'Block1:Zone2'}
PMV_CSV = pmv_tests.CSV_NAME


def _rows(columns):
    return pd.DataFrame({'Date/Time': [' 01/01  01:00:00', ' 01/01  02:00:00'],
                         **{column: [1.0, 2.0] for column in columns}}, index=[3, 4])


def _model_not_needed():
    raise AssertionError('The model has been asked for')


def test_the_areas_that_the_csv_file_lacks_are_those_of_the_eio_file(tmp_path):
    (tmp_path / PMV_CSV.replace('.csv', '.eio')).write_text(EIO, encoding='latin-1')
    rows = _rows(['BLOCK1:ZONE1:Zone Operative Temperature [C](Daily)', 'EMS:aPMV_Block1_Zone2 [](Daily)'])

    filled, check = add_missing_geometry(rows, GeometryCheck(str(tmp_path / PMV_CSV), 1.0, 'none'), 'Daily',
                                         lambda: ZONES)

    # The names of the EMS outputs of the ACCIS
    added = {'EMS:Zone Floor Area_Block1_Zone1 [m2](Daily)': 30.10, 'EMS:Zone Floor Area_Block1_Zone2 [m2](Daily)': 36.20,
             'EMS:Zone Air Volume_Block1_Zone1 [m3](Daily)': 105.33, 'EMS:Zone Air Volume_Block1_Zone2 [m3](Daily)': 126.71}
    assert list(filled.columns) == [*rows.columns, *added]
    for column, value in added.items():
        assert filled[column].tolist() == [value, value]
    assert filled.index.tolist() == [3, 4]
    assert check == GeometryCheck(str(tmp_path / PMV_CSV), 1.0, 'eio', (), tuple(added))


def test_only_the_occupied_zones_with_outputs_get_their_areas(tmp_path):
    line = next(line for line in EIO.splitlines() if line.startswith(' Zone Information, BLOCK1:ZONE1,'))
    eio = EIO.replace(line, line + '\n' + line.replace('BLOCK1:ZONE1,', 'BLOCK1:ZONE10,'))
    (tmp_path / PMV_CSV.replace('.csv', '.eio')).write_text(eio, encoding='latin-1')
    check = GeometryCheck(str(tmp_path / PMV_CSV), 1.0, 'none')
    zones = {**ZONES, 'Block1_Zone10': 'Block1:Zone10'}
    outputs = ['BLOCK1:ZONE10:Zone Operative Temperature [C](Hourly)', 'EMS:PMV_BLOCK1_ZONE2 [](Hourly)']

    def areas(zones):
        filled, found = add_missing_geometry(_rows(outputs), check, 'Hourly', lambda: zones,
                                             lambda columns: [c for c in columns if FLOOR_AREA in c])
        return list(found.from_eio)

    # Zone1 has no outputs: its name is part of that of Zone10
    assert areas(zones) == ['EMS:Zone Floor Area_Block1_Zone2 [m2](Hourly)',
                            'EMS:Zone Floor Area_Block1_Zone10 [m2](Hourly)']
    # Zone10 is not occupied
    assert areas(ZONES) == ['EMS:Zone Floor Area_Block1_Zone2 [m2](Hourly)']


def test_the_letter_in_the_name_of_a_zone_is_not_the_units_of_its_outputs(tmp_path):
    # Until 2027-01-01, the zone of this column was 'OFFICE', which the simulation does not have
    eio = EIO.replace('BLOCK1:ZONE1', 'OFFICE [A]')
    (tmp_path / PMV_CSV.replace('.csv', '.eio')).write_text(eio, encoding='latin-1')
    rows = _rows(['OFFICE [A]:Zone Operative Temperature [C](Hourly)'])

    filled, _ = add_missing_geometry(rows, GeometryCheck(str(tmp_path / PMV_CSV), 1.0, 'none'), 'Hourly',
                                     lambda: {'Office__A_': 'Office [A]'})

    assert filled['EMS:Zone Floor Area_Office__A_ [m2](Hourly)'].tolist() == [30.10, 30.10]


def test_the_zones_are_those_of_the_accis_of_the_idf_beside_the_csv_file(tmp_path):
    # A zone named after its space and its occupants
    (tmp_path / CSV.replace('.csv', '.eio')).write_text(EIO, encoding='latin-1')
    (tmp_path / (CSV.rsplit('[', 1)[0] + '.idf')).write_text(
        _idf_text(zones=[('Space_1_People', 'Block1:Zone1')]), encoding='latin-1')
    rows = _rows(['BLOCK1:ZONE1:Zone Operative Temperature [C](Hourly)'])

    filled, check = add_missing_geometry(rows, GeometryCheck(str(tmp_path / CSV), 1.0, 'none'), 'Hourly',
                                         _model_not_needed)

    assert filled['EMS:Zone Floor Area_SPACE_1_PEOPLE [m2](Hourly)'].tolist() == [30.10, 30.10]


def test_the_areas_that_the_simulation_reports_are_left(tmp_path):
    check = GeometryCheck(str(tmp_path / CSV), 1.0, 'idf')
    rows = _rows([*_values(), 'BLOCK1:ZONE1:Zone Operative Temperature [C](Hourly)'])
    # Without an eio file there is nothing to add
    without = _rows(['BLOCK1:ZONE1:Zone Operative Temperature [C](Hourly)'])
    assert add_missing_geometry(without, check, 'Hourly', _model_not_needed) == (without, check)

    (tmp_path / CSV.replace('.csv', '.eio')).write_text(EIO, encoding='latin-1')
    filled, found = add_missing_geometry(rows, check, 'Hourly', _model_not_needed)

    assert filled is rows and found is check


def _pmv_columns(model):
    """The outputs of a simulation of the setpoints of the aPMV, with the cooling of each zone."""
    columns, _ = pmv_tests._outputs(model, 'apmv')
    for number, zone in enumerate(model['building'].idfobjects['ZONE']):
        columns[f'{zone.Name.upper()} VRF INDOOR UNIT DX COOLING COIL:Cooling Coil Total Cooling Rate [W](Hourly)'] = \
            [301.0 * (number + 1), 0.0]
    return columns


@pytest.mark.parametrize('model, eio_zones', [
    (pmv_tests.DESIGNBUILDER, ('BLOCK1:ZONE1', 'BLOCK1:ZONE2')),
    (pmv_tests.RESIDENTIAL, ('FLOOR_1_ZONE', 'FLOOR_2_ZONE')),
    (pmv_tests.TWO_PEOPLE, ('BLOCK1:ZONE1', 'BLOCK1:ZONE2')),
], ids=['designbuilder', 'residential', 'two_people'])
def test_table_divides_the_energy_of_the_setpoints_of_the_pmv_by_the_areas_of_the_eio_file(
        tmp_path, monkeypatch, capsys, model, eio_zones):
    eio = EIO.replace('BLOCK1:ZONE1', eio_zones[0]).replace('BLOCK1:ZONE2', eio_zones[1])
    (tmp_path / PMV_CSV.replace('.csv', '.eio')).write_text(eio, encoding='latin-1')

    table = pmv_tests._table(tmp_path, monkeypatch, model, _pmv_columns(model), energy_units_in_kwh=False,
                             level_agg_func=['sum'])

    first, second = model['zone_names']
    values = {column: table.df[column].tolist() for column in table.df.columns}
    assert values[f'{first}_Zone Floor Area (m2)'] == [30.10, 30.10]
    assert values[f'{second}_Zone Air Volume (m3)'] == [126.71, 126.71]
    assert values[f'{first}_Cooling Energy Demand (Wh/m2)'] == pytest.approx([10.0, 0.0])
    assert values[f'{second}_Cooling Energy Demand (Wh/m2)'] == pytest.approx([602.0 / 36.20, 0.0])
    assert values['Building_Total_Zone Floor Area (m2) (summed)'] == pytest.approx([66.30, 66.30])
    for group in (model['block'], 'Building'):
        assert values[f'{group}_Total_Cooling Energy Demand (Wh/m2) (summed)'] == pytest.approx([903.0 / 66.30, 0.0])
    [check] = table.geometry_checks
    assert (check.factor, check.evidence, len(check.from_eio)) == (1.0, 'eio', 4)
    printed = capsys.readouterr().out
    assert 'have not been divided by a floor area' not in printed and 'have no value (NaN)' not in printed


def test_table_with_simulations_with_and_without_the_areas(tmp_path, monkeypatch):
    # The ACCIS reports 10 and 20 m2 in the tests of Table; the eio file of the other simulation has 30.10 and 36.20
    accis = table_tests._outputs(table_tests.DESIGNBUILDER['building'], table_tests.DESIGNBUILDER['ems_suffixes'])
    pmv_tests._write_csv(tmp_path / table_tests.CSV_NAME, accis)
    (tmp_path / PMV_CSV.replace('.csv', '.eio')).write_text(EIO, encoding='latin-1')

    table = pmv_tests._table(tmp_path, monkeypatch, pmv_tests.DESIGNBUILDER, _pmv_columns(pmv_tests.DESIGNBUILDER),
                             datasets=[table_tests.CSV_NAME, PMV_CSV], frequency='runperiod',
                             energy_units_in_kwh=False)

    assert table.df['Block1:Zone1_Zone Floor Area (m2)'].tolist() == [10.0, 30.10]
    assert table.df['Building_Total_Cooling Energy Demand (Wh/m2) (summed)'].tolist() == \
        pytest.approx([1000.0 / 30.0, 903.0 / 66.30])
    assert [len(check.from_eio) for check in table.geometry_checks] == [0, 4]


def test_output_cols_to_keep_leaves_out_the_areas_of_the_eio_file(tmp_path, monkeypatch):
    (tmp_path / PMV_CSV.replace('.csv', '.eio')).write_text(EIO, encoding='latin-1')
    temperature = 'BLOCK1:ZONE1:Zone Operative Temperature [C](Hourly)'

    table = pmv_tests._table(tmp_path, monkeypatch, pmv_tests.DESIGNBUILDER, _pmv_columns(pmv_tests.DESIGNBUILDER),
                             output_cols_to_keep=[temperature], level=[])

    assert not [column for column in table.df.columns if 'Floor Area' in column]
    assert table.geometry_checks[0].from_eio == ()


# EnergyPlus ------------------------------------------------------------------------------------------------------

def _energyplus():
    folder = find_energyplus('25.1', required=False)
    return folder if folder is not None and SAMPLE_IDF.exists() and EPW.exists() else None


needs_energyplus = pytest.mark.skipif(_energyplus() is None,
                                      reason='needs EnergyPlus 25.1 and the sample files of the repository')


@needs_energyplus
def test_the_outputs_of_a_simulation_are_the_area_and_the_volume_of_the_eio_file(tmp_path, monkeypatch):
    from accim.sim.accis import AddAccis, load_idf

    shutil.copy(SAMPLE_IDF, tmp_path / 'TestModel.idf')
    model = load_idf(tmp_path / 'TestModel.idf')
    run_period = model.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 7, 15
    run_period.End_Month, run_period.End_Day_of_Month = 7, 16
    model.save()
    monkeypatch.chdir(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        AddAccis(script_type='vrf_ac', supply_air_temp_input_method='temperature difference', output_type='standard',
                 output_frequencies=['timestep', 'hourly', 'daily', 'runperiod'], keep_existing_outputs=False,
                 energyplus_version='auto', setpoint_type='temperature', comfort_standard=[1], category=[2],
                 comfort_mode=[3], confirm=True, verbose=False)
    [idf] = tmp_path.glob('TestModel[[]*.idf')
    out = tmp_path / 'out'
    result = subprocess.run([str(_energyplus() / 'energyplus.exe'), '-d', str(out), '-p', 'run', '-s', 'C', '-r',
                             '-x', '-w', str(EPW), str(idf)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout[-3000:]

    results = pd.read_csv(out / 'run.csv')
    columns = geometry_columns(results.columns)
    information = read_zone_information(out / 'run.eio')
    # The area and the volume of the two zones, at the four frequencies
    assert len(columns) == 2 * 2 * 4
    eio_columns = {FLOOR_AREA: 'Floor Area {m2}', AIR_VOLUME: 'Volume {m3}'}
    for column, (output, suffix) in columns.items():
        values = results[column].dropna()
        true = information.loc[suffix.replace('_', ':'), eio_columns[output]]
        assert len(values) and values.nunique() == 1
        # The eio file has two decimals
        assert values.iloc[0] == pytest.approx(true, abs=0.006)
    check = check_geometry_outputs(out / 'run.csv', {column: results[column].dropna().iloc[0] for column in columns})
    assert (check.factor, check.evidence, check.differences) == (1.0, 'eio', ())
    assert zone_geometry.geometry_warning([check]) is None


@needs_energyplus
def test_the_energy_per_floor_area_of_the_simulations_that_do_not_report_the_areas(tmp_path, monkeypatch):
    # The sample model for 2 days of July with the simplified outputs of AddAccis, and with the setpoints of the aPMV
    from accim.data.postprocessing.main import Table
    from accim.sim import apmv
    from accim.sim.accis import AddAccis, load_idf

    shutil.copy(SAMPLE_IDF, tmp_path / 'TestModel.idf')
    model = load_idf(tmp_path / 'TestModel.idf')
    run_period = model.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 7, 15
    run_period.End_Month, run_period.End_Day_of_Month = 7, 16
    model.save()
    monkeypatch.chdir(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        AddAccis(script_type='vrf_ac', supply_air_temp_input_method='temperature difference',
                 output_type='simplified', output_frequencies=['hourly'], keep_existing_outputs=False,
                 energyplus_version='auto', setpoint_type='temperature', comfort_standard=[1], category=[2],
                 comfort_mode=[3], confirm=True, verbose=False)
        [simplified] = tmp_path.glob('TestModel[[]*.idf')
        building = load_idf(tmp_path / 'TestModel.idf')
        apmv.add_vrf_system(building, verbose=False)
        apmv.apply_apmv_setpoints(building, verbose=False)
        building.newidfobject('Output:Variable', Key_Value='*', Variable_Name='Cooling Coil Total Cooling Rate',
                              Reporting_Frequency='Hourly')
        building.saveas(str(tmp_path / 'TestModel_aPMV.idf'))
    for idf in (simplified, tmp_path / 'TestModel_aPMV.idf'):
        result = subprocess.run([str(_energyplus() / 'energyplus.exe'), '-d', str(tmp_path), '-p',
                                 f'{idf.stem}[Seville', '-s', 'C', '-r', '-x', '-w', str(EPW), str(idf)],
                                capture_output=True, text=True)
        assert result.returncode == 0, result.stdout[-3000:]

        csv = tmp_path / f'{idf.stem}[Seville.csv'
        assert not geometry_columns(pd.read_csv(csv, nrows=0).columns)
        information = read_zone_information(csv.with_suffix('.eio'))
        tables = [Table(datasets=[csv.name], source_frequency='hourly', frequency='runperiod', standard_outputs=True,
                        level=['building'], level_agg_func=['sum'], idf_path=str(idf), verbose=False,
                        energy_units_in_kwh=False, normalised_energy_units=per_area) for per_area in (True, False)]

        per_area, energy = (table.df.iloc[0] for table in tables)
        area = information['Floor Area {m2}']
        assert energy['Building_Total_Cooling Energy Demand (Wh) (summed)'] > 0
        assert per_area['Building_Total_Cooling Energy Demand (Wh/m2) (summed)'] == pytest.approx(
            energy['Building_Total_Cooling Energy Demand (Wh) (summed)'] / area.sum())
        for zone in ('Block1:Zone1', 'Block1:Zone2'):
            assert per_area[f'{zone}_Cooling Energy Demand (Wh/m2)'] == pytest.approx(
                energy[f'{zone}_Cooling Energy Demand (Wh)'] / area[zone.upper()])
        assert len(tables[0].geometry_checks[0].from_eio) == 4


@needs_energyplus
def test_the_zones_with_multipliers_add_up_to_the_meters_of_the_building(tmp_path, monkeypatch):
    # The sample model for a day of July, with a zone that stands for 6: a multiplier of 2 and a zone list of 3
    from accim.data.postprocessing.main import Table
    from accim.sim.accis import AddAccis, load_idf

    shutil.copy(SAMPLE_IDF, tmp_path / 'TestModel.idf')
    model = load_idf(tmp_path / 'TestModel.idf')
    run_period = model.idfobjects['RunPeriod'][0]
    run_period.Begin_Month = run_period.End_Month = 7
    run_period.Begin_Day_of_Month = run_period.End_Day_of_Month = 15
    [zone] = [zone for zone in model.idfobjects['Zone'] if zone.Name == 'Block1:Zone2']
    zone.Multiplier = 2
    model.newidfobject('ZoneList', Name='Floors', Zone_1_Name='Block1:Zone2')
    model.newidfobject('ZoneGroup', Name='Tower', Zone_List_Name='Floors', Zone_List_Multiplier=3)
    model.save()
    monkeypatch.chdir(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        AddAccis(script_type='vrf_ac', supply_air_temp_input_method='temperature difference', output_type='standard',
                 output_frequencies=['hourly'], keep_existing_outputs=False, energyplus_version='auto',
                 setpoint_type='temperature', comfort_standard=[1], category=[2], comfort_mode=[0], confirm=True,
                 verbose=False)
    [idf] = tmp_path.glob('TestModel[[]*.idf')
    result = subprocess.run([str(_energyplus() / 'energyplus.exe'), '-d', str(tmp_path), '-p', f'{idf.stem}[Seville',
                             '-s', 'C', '-r', '-x', '-w', str(EPW), str(idf)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout[-3000:]
    csv = tmp_path / f'{idf.stem}[Seville.csv'
    raw = pd.read_csv(csv).select_dtypes('number').sum()

    def table(per_area):
        return Table(datasets=[csv.name], source_frequency='hourly', frequency='runperiod', standard_outputs=True,
                     level=['building'], level_agg_func=['sum', 'mean'], idf_path=str(idf), verbose=False,
                     energy_units_in_kwh=False, normalised_energy_units=per_area).df.iloc[0]

    energy, per_area = table(False), table(True)
    # The demand of the building is that of its meter
    [meter] = [column for column in raw.index if column.startswith('EnergyTransfer:HVAC')]
    demand = energy['Building_Total_Total Energy Demand (Wh) (summed)']
    assert demand == pytest.approx(raw[meter] / 3600)
    # The energy of a zone is that of one of the 6
    [coil] = [column for column in raw.index if column.startswith('BLOCK1:ZONE2 VRF INDOOR UNIT DX COOLING COIL')]
    assert energy['Block1:Zone2_Cooling Energy Demand (Wh)'] == pytest.approx(raw[coil] / 6)
    # The floor area counts the 6 zones
    area = 30.0953 + 6 * 36.2018
    assert per_area['Building_Total_Zone Floor Area (m2) (summed)'] == pytest.approx(area, abs=0.001)
    assert per_area['Building_Total_Total Energy Demand (Wh/m2) (summed)'] == pytest.approx(demand / area, rel=1e-5)
    assert per_area['Whole Building Facility Total HVAC Electricity Demand Rate (Wh/m2)'] == pytest.approx(
        energy['Whole Building Facility Total HVAC Electricity Demand Rate (Wh)'] / area, rel=1e-5)
    assert per_area['Block1:Zone2_Cooling Energy Demand (Wh/m2)'] == pytest.approx(raw[coil] / 6 / 36.2018, rel=1e-5)
