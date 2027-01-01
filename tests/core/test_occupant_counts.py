"""Tests of accim.data.postprocessing.occupant_counts: the occupants of each zone in the CSV files of the models of
accim 1.1.0 or earlier, which Table divides by the timesteps of each row (2026-12-31).

Those models declare the EMS output People Occupant Count_<zone> as Summed, so EnergyPlus adds up the timesteps of each
hour, day, month or run period. In two days of the sample model with 6 timesteps an hour, a zone with 4.018 occupants
(1.507 on average) had 24.110 in the hourly rows of Table, 216.99 in the daily ones and 433.99 in the run period.
"""
import os
import shutil
import subprocess
import warnings
from pathlib import Path

import pandas as pd
import pytest

from accim.data.postprocessing.occupant_counts import (OccupantCheck, _timesteps_of_objects, occupants_warning,
                                                       read_timesteps_per_hour)
from accim.energyplus import find_energyplus

from .test_table_arguments import CSV_NAME, DESIGNBUILDER, _columns, _table

pytestmark = pytest.mark.filterwarnings('ignore::pandas.errors.PerformanceWarning')

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
EPW = REPO / 'Seville_Present.epw'

IDF_NAME = CSV_NAME.rsplit('[', 1)[0] + '.idf'
EIO_NAME = CSV_NAME.replace('.csv', '.eio')
TIMESTEP = 'Timestep,\n    6;                        !- Number of Timesteps per Hour\n'
#: The occupants of the first zone in the two rows of the files, and the rows of each frequency with their hours
OCCUPANTS = [3.0, 5.0]
ROWS = {
    'hourly': ('Hourly', [' 01/01  01:00:00', ' 01/01  02:00:00'], [1, 1]),
    'daily': ('Daily', ['01/01', '01/02'], [24, 24]),
    'monthly': ('Monthly', ['January', 'February'], [744, 672]),
    'runperiod': ('RunPeriod', ['simdays=365'], [8760]),
}


def _idf_text(data_type='Summed', timestep=TIMESTEP, more=''):
    """The objects of an IDF of the ACCIS that the check reads, as eppy writes them."""
    outputs = [f'EnergyManagementSystem:OutputVariable,\n    People Occupant Count_{suffix},    !- Name\n'
               f'    Occ_count_{suffix},    !- EMS Variable Name\n    {data_type},    !- Type of Data in Variable\n'
               f'    ZoneTimestep;             !- Update Frequency\n' for suffix in DESIGNBUILDER['ems_suffixes']]
    return '\n'.join([timestep, *outputs, more])


def _simulation(folder, frequency='hourly', timesteps=6, idf=None, eio=None):
    """The dates and the outputs of a CSV file, with the sums of the timesteps of the occupants of its zones, and the
    files beside it."""
    token, stamps, hours = ROWS[frequency]
    first, second = [f'EMS:People Occupant Count_{suffix} []({token})' for suffix in DESIGNBUILDER['ems_suffixes']]
    columns = {name: values[:len(stamps)] for name, values in _columns(DESIGNBUILDER, token=token).items()}
    columns[first] = [occupants * timesteps * hour for occupants, hour in zip(OCCUPANTS, hours)]
    columns[second] = [0.0] * len(stamps)
    if idf is not None:
        (folder / IDF_NAME).write_text(idf, encoding='utf-8')
    if eio is not None:
        (folder / EIO_NAME).write_text(eio, encoding='latin-1')
    return stamps, columns


def _table_of(tmp_path, monkeypatch, simulation, source_frequency='hourly', frequency=None, **kwargs):
    """The table, and the occupants of the first zone in it."""
    stamps, columns = simulation
    arguments = dict(standard_outputs=False, halved_floor_areas=False, verbose=False)
    table = _table(tmp_path, monkeypatch, stamps=stamps, columns=columns, source_frequency=source_frequency,
                   frequency=frequency or source_frequency, **dict(arguments, **kwargs))
    return table, [table.df[column].tolist() for column in table.df.columns
                   if str(column).upper().startswith('EMS:PEOPLE OCCUPANT COUNT_BLOCK1:ZONE1 ')]


# The sums are divided ------------------------------------------------------------------------------------------------

@pytest.mark.filterwarnings('ignore:Table could not find out everything about the rows')
@pytest.mark.parametrize('frequency', list(ROWS))
def test_the_sums_of_the_timesteps_are_divided_by_them(tmp_path, monkeypatch, frequency):
    simulation = _simulation(tmp_path, frequency, idf=_idf_text())

    with pytest.warns(UserWarning, match='are the sums of the timesteps of each row') as caught:
        table, [occupants] = _table_of(tmp_path, monkeypatch, simulation, frequency)

    hours = ROWS[frequency][2]
    assert occupants == pytest.approx(OCCUPANTS[:len(hours)])
    [message] = [str(w.message) for w in caught if 'numbers of occupants' in str(w.message)]
    assert repr(CSV_NAME) in message
    [check] = table.occupant_checks
    assert (os.path.basename(check.csv), check.timesteps_per_hour, check.summed) == (CSV_NAME, 6, True)
    # Aggregated, they are the mean of the rows, each with the weight of its hours
    with pytest.warns(UserWarning, match='are the sums of the timesteps of each row'):
        _, [mean] = _table_of(tmp_path, monkeypatch, simulation, frequency, 'runperiod')
    assert mean == pytest.approx([sum(o * h for o, h in zip(OCCUPANTS, hours)) / sum(hours)])


def test_the_timesteps_are_those_of_the_eio_file_before_those_of_the_idf(tmp_path, monkeypatch):
    # 20 with the finite differences of the constructions, although the IDF has 6
    eio = 'Program Version,EnergyPlus, Version 25.1.0\n! <Timesteps per Hour>, #TimeSteps, Minutes per TimeStep ' \
          '{minutes}\n Timesteps per Hour, 20,  3\n'
    simulation = _simulation(tmp_path, timesteps=20, idf=_idf_text(more='HeatBalanceAlgorithm,\n'
                                                                       '    ConductionFiniteDifference;\n'), eio=eio)
    assert read_timesteps_per_hour(tmp_path / EIO_NAME) == 20

    with pytest.warns(UserWarning, match='are the sums of the timesteps of each row'):
        table, [occupants] = _table_of(tmp_path, monkeypatch, simulation)

    assert occupants == pytest.approx(OCCUPANTS)
    assert [check.timesteps_per_hour for check in table.occupant_checks] == [20]


def test_an_eio_file_without_the_timesteps_of_each_hour(tmp_path):
    (tmp_path / EIO_NAME).write_text('Program Version,EnergyPlus, Version 25.1.0\n', encoding='latin-1')

    assert read_timesteps_per_hour(tmp_path / EIO_NAME) is None


@pytest.mark.parametrize('objects, timesteps', [
    ([['Timestep', '6'], ['HeatBalanceAlgorithm', 'ConductionTransferFunction', '200']], 6),
    ([['TIMESTEP', '4'], ['PerformancePrecisionTradeoffs', 'No', 'ScriptF', 'Normal']], 4),
    # EnergyPlus uses others: 4, 6, 20 and 1 (measured with the versions 8.9 to 26.2; the last one, with 9.4 and 25.1)
    ([['Zone', 'Zone 1']], None),
    ([['Timestep', '7']], None),
    ([['Timestep', '4'], ['HeatBalanceAlgorithm', 'ConductionFiniteDifference']], None),
    ([['Timestep', '6'], ['PerformancePrecisionTradeoffs', 'No', 'ScriptF', 'Mode01']], None),
])
def test_the_timesteps_of_an_idf_are_believed_if_energyplus_uses_them(objects, timesteps):
    assert _timesteps_of_objects(objects) == timesteps


# The sums that cannot be divided, and the files without evidence ------------------------------------------------------

@pytest.mark.parametrize('idf, reason', [
    (None, 'there is no IDF beside it'),
    ('Version,\n    25.1;\n', 'the IDF beside it does not declare these outputs'),
    (_idf_text(timestep=''), 'they are the sums of the timesteps, but the timesteps of each hour are not known without '
                             'the eio file of the simulation beside it'),
])
def test_the_files_that_cannot_be_checked_are_named_and_left(tmp_path, monkeypatch, idf, reason):
    simulation = _simulation(tmp_path, idf=idf)

    with pytest.warns(UserWarning, match='could not be checked, and are left as they are') as caught:
        table, [occupants] = _table_of(tmp_path, monkeypatch, simulation)

    assert occupants == [18.0, 30.0]
    [message] = [str(w.message) for w in caught if 'numbers of occupants' in str(w.message)]
    assert f'{CSV_NAME!r} ({reason})' in message
    [check] = table.occupant_checks
    assert (check.summed, check.not_checked) == (False, reason)


def test_an_idf_modified_after_the_simulation_is_no_evidence(tmp_path, monkeypatch):
    # The model was generated again with this version of accim, but not simulated
    simulation = _simulation(tmp_path, idf=_idf_text('Averaged'))
    os.utime(tmp_path / IDF_NAME, (4_000_000_000, 4_000_000_000))

    with pytest.warns(UserWarning, match='the IDF beside it was modified after it was written'):
        _, [occupants] = _table_of(tmp_path, monkeypatch, simulation)

    assert occupants == [18.0, 30.0]


@pytest.mark.filterwarnings('ignore:Table could not find out everything about the rows')
def test_a_run_period_whose_days_are_not_known_is_left(tmp_path, monkeypatch):
    # A file of EnergyPlus with the outputs of the run period only has the month in which it ends
    _, columns = _simulation(tmp_path, 'runperiod', idf=_idf_text())

    with pytest.warns(UserWarning, match='but the days of its run period are not known without the eio file'):
        _, [occupants] = _table_of(tmp_path, monkeypatch, (['December'], columns), 'runperiod')

    assert occupants == [3.0 * 6 * 8760]


# Nothing to tell -----------------------------------------------------------------------------------------------------

def test_the_occupants_of_the_models_of_this_version_are_left_without_a_word(tmp_path, monkeypatch):
    simulation = _simulation(tmp_path, timesteps=1, idf=_idf_text('Averaged'))

    with warnings.catch_warnings():
        warnings.simplefilter('error', UserWarning)
        table, [occupants] = _table_of(tmp_path, monkeypatch, simulation)

    assert occupants == OCCUPANTS
    assert [(check.summed, check.not_checked) for check in table.occupant_checks] == [(False, '')]


def test_the_rows_of_the_timesteps_have_the_occupants(tmp_path, monkeypatch):
    columns = {name.replace('(Hourly)', '(TimeStep)'): values for name, values in _simulation(
        tmp_path, timesteps=1, idf=_idf_text())[1].items()}

    with warnings.catch_warnings():
        warnings.simplefilter('error', UserWarning)
        _, [occupants] = _table_of(tmp_path, monkeypatch, ([' 01/01  00:30:00', ' 01/01  01:00:00'], columns),
                                   'timestep', 'hourly')

    assert occupants == [4.0]


def test_nothing_is_said_of_an_output_that_is_not_in_the_table(tmp_path, monkeypatch):
    # The standard outputs do not have the occupants, and the file has no IDF beside it
    simulation = _simulation(tmp_path)

    with warnings.catch_warnings():
        warnings.simplefilter('error', UserWarning)
        table, occupants = _table_of(tmp_path, monkeypatch, simulation, standard_outputs=True)

    assert occupants == [] and [check.not_checked for check in table.occupant_checks] == ['']


def test_the_warning_names_three_files_of_each_kind():
    checks = [OccupantCheck(f'folder/{n}.csv', 6) for n in range(4)]
    checks += [OccupantCheck(f'{n}.csv', not_checked='there is no IDF beside it') for n in range(4, 9)]
    checks += [OccupantCheck('other.csv', not_checked='another reason'), OccupantCheck('right.csv')]

    message = occupants_warning(checks)

    assert "CSV files of 4 simulation(s) are the sums of the timesteps of each row" in message
    assert "(found in their IDF files): '0.csv', '1.csv', '2.csv' and 1 more." in message
    assert 'CSV files of 6 simulation(s) could not be checked' in message
    assert "'4.csv', '5.csv', '6.csv' and 2 more (there is no IDF beside it); 'other.csv' (another reason)." in message
    assert 'right.csv' not in message and occupants_warning([OccupantCheck('right.csv')]) is None


# EnergyPlus ----------------------------------------------------------------------------------------------------------

@pytest.mark.skipif(find_energyplus('25.1', required=False) is None or not (SAMPLE_IDF.exists() and EPW.exists()),
                    reason='needs EnergyPlus 25.1 and the sample files of the repository')
def test_the_occupants_of_an_old_model_are_those_of_energyplus(tmp_path, monkeypatch):
    """The sample model for two days of May, with the output declared as accim 1.1.0 did, against the output 'Zone
    People Occupant Count' of EnergyPlus, at every frequency."""
    from accim.data.postprocessing.main import Table
    from accim.sim.accis import add_accis_to_idf, load_idf

    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    idf = load_idf(tmp_path / 'model.idf')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(idf, script_type='vrf_ac', supply_air_temp_input_method='temperature difference',
                         output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                         setpoint_type='temperature', verbose=False)
    [period] = idf.idfobjects['RunPeriod']
    period.Begin_Month = period.End_Month = 5
    period.Begin_Day_of_Month, period.End_Day_of_Month = 6, 7
    idf.removeallidfobjects('Output:Variable')
    zones = {'Block1_Zone1': 'BLOCK1:ZONE1', 'Block1_Zone2': 'BLOCK1:ZONE2'}
    for output in idf.idfobjects['EnergyManagementSystem:OutputVariable']:
        if output.Name.startswith('People Occupant Count_'):
            output.Type_of_Data_in_Variable = 'Summed'
    for frequency in ('Hourly', 'Daily', 'Monthly', 'RunPeriod'):
        for variable in ['Zone People Occupant Count'] + [f'People Occupant Count_{zone}' for zone in zones]:
            idf.newidfobject('Output:Variable', Key_Value='*', Variable_Name=variable, Reporting_Frequency=frequency)
    idf.saveas(str(tmp_path / IDF_NAME))
    result = subprocess.run([str(find_energyplus('25.1') / 'energyplus.exe'), '-d', str(tmp_path / 'out'), '-r', '-w',
                             str(EPW), str(tmp_path / IDF_NAME)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout[-3000:]
    shutil.copy(tmp_path / 'out' / 'eplusout.csv', tmp_path / CSV_NAME)
    shutil.copy(tmp_path / 'out' / 'eplusout.eio', tmp_path / EIO_NAME)

    in_the_file = pd.read_csv(tmp_path / CSV_NAME)['EMS:People Occupant Count_Block1_Zone2 [](RunPeriod)'].max()
    assert in_the_file == pytest.approx(433.987, abs=0.001)
    for source, frequency in (('hourly', 'hourly'), ('hourly', 'daily'), ('daily', 'daily'), ('monthly', 'monthly'),
                              ('monthly', 'runperiod'), ('runperiod', 'runperiod')):
        with pytest.warns(UserWarning, match='are the sums of the timesteps of each row'):
            table = Table(path=str(tmp_path), datasets=[CSV_NAME], source_frequency=source, frequency=frequency,
                          standard_outputs=False, idf_path=str(tmp_path / IDF_NAME), verbose=False, level=[])
        columns = {str(column).upper().split(' [')[0]: column for column in table.df.columns}
        for zone in zones.values():
            occupants = table.df[columns[f'EMS:PEOPLE OCCUPANT COUNT_{zone}']]
            assert occupants.max() > 1
            assert occupants.tolist() == pytest.approx(table.df[columns[f'{zone}:ZONE PEOPLE OCCUPANT COUNT']].tolist())
