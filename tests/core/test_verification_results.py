"""Tests for what :func:`accim.utils.verification.verify_accim_simulation` says since 2027-01-01 of three defects that
no check saw, found with models broken on purpose: the hour counters of the zones (check 6, ``Check6_HourCounters``), a
zone beyond its setpoint with its HVAC system off (check 1), and a simulation that did not end."""
import numpy as np
import pytest

from accim.utils import verification

from .test_verification import (EPW, ZONES, _add_accis, _energyplus, _frame, _run_energyplus, _timestamps,
                                _verify_outputs, _zone_columns)

needs_energyplus = pytest.mark.skipif(_energyplus() is None or not EPW.exists(),
                                      reason='needs EnergyPlus 25.1 and the sample files of the repository')
ZONE = ZONES[0]
#: The outputs of the hour counters, and their EMS variables (accim.sim.ems.objects)
COUNTERS = {
    'Occupied Hours': 'OccHours', 'Comfortable Hours_No Applicability': 'ComfHoursNoApp',
    'Occupied Comfortable Hours_No Applicability': 'OccComfHoursNoApp',
    'Occupied Discomfortable Hours_No Applicability': 'OccDiscomfHoursNoApp',
    'Comfortable Hours_Applicability': 'ComfHours',
    'Discomfortable Applicable Hot Hours': 'DiscomfAppHotHours',
    'Discomfortable Applicable Cold Hours': 'DiscomfAppColdHours',
    'Discomfortable Non Applicable Hot Hours': 'DiscomfNonAppHotHours',
    'Discomfortable Non Applicable Cold Hours': 'DiscomfNonAppColdHours'}


@pytest.fixture(scope='module')
def building(tmp_path_factory):
    return _add_accis(tmp_path_factory.mktemp('model'), 'timestep', None, comfort_standard=[1], category=[2],
                      comfort_mode=[3])


def _counted(building, days=3):
    """The outputs of the zone at timestep frequency, whose hour counters are those of its programs CountHours_<zone>
    and CountHoursNoApp_<zone>, run with the Erl interpreter of accim with random temperatures and occupants."""
    from accim.sim.ems.erl import ErlProgramSet, variables_in_programs
    from accim.sim.ems.programs import get_program_lines

    programs = {name: get_program_lines(building.getobject('EnergyManagementSystem:Program', name))
                for name in (f'CountHours_{ZONE}', f'CountHoursNoApp_{ZONE}')}
    erl = ErlProgramSet(programs, global_variables=set().union(*variables_in_programs(programs).values()))
    erl.strict = True
    rows = days * 144
    rng = np.random.default_rng(20270101)
    temperature, occupants = rng.uniform(16, 32, rows), rng.integers(0, 3, rows).astype(float)
    lower, upper = rng.uniform(19, 22, rows), rng.uniform(25, 28, rows)
    # A running mean below, within and above the limits of INT EN16798 (10 and 30 °C)
    running_mean = rng.uniform(5, 35, rows)
    counters = {name: np.empty(rows) for name in COUNTERS}
    for row in range(rows):
        # The EMS reads the temperature of the timestep before (that of the first one is of the warm-up days)
        for name, value in {f'{ZONE}_OpT': temperature[row - 1] if row else 22.0, 'AHSTnoTol': lower[row],
                            'ACSTnoTol': upper[row], f'Occ_count_{ZONE}': occupants[row], 'RMOT': running_mean[row],
                            'PMOT': running_mean[row], 'ComfStand': 1.0, 'AHSTall': 10.0, 'ACSTaul': 30.0,
                            'ZoneTimeStep': 1 / 6}.items():
            erl.set(name, value)
        for program in programs:
            erl.run(program)
        for name, variable in COUNTERS.items():
            counters[name][row] = erl.get(f'{variable}_{ZONE}')
    return {('BLOCK1:ZONE1', 'Zone Operative Temperature', 'C'): temperature,
            ('EMS', f'People Occupant Count_{ZONE}', ''): occupants,
            ('EMS', f'Adaptive Heating Setpoint Temperature_No Tolerance_{ZONE}', 'C'): lower,
            ('EMS', f'Adaptive Cooling Setpoint Temperature_No Tolerance_{ZONE}', 'C'): upper,
            **{('EMS', f'{name}_{ZONE}', 'H'): values for name, values in counters.items()}}


def _check(building, columns, frequency='Timestep', tolerance=1e-3):
    timestamps = _timestamps(begin='07/01', days=3)
    mismatches, lines = verification._hour_counter_mismatches(
        building, {frequency: _frame(timestamps, columns)}, tolerance)
    ends = [timestamp.strip() for timestamp in timestamps]
    return [(ends.index(row['timestep']), row['description'].split(f' of {ZONE} ')[0]) for row in mismatches], lines


def test_the_hour_counters_are_those_of_their_programs(building):
    columns = _counted(building)
    # There are hours of the nine kinds
    assert all(0 < (values > 0).sum() < 432 for column, values in columns.items() if 'Hours' in column[1])
    found, lines = _check(building, columns)
    assert found == [] and len(lines) == 2
    assert lines[1].startswith(f"  '{ZONE}' Check6_HourCounters (") and ': 0 mismatch(es) in 431 timesteps' in lines[1]
    # Whatever calculation_tolerance is: the timesteps in which the temperature is so near a setpoint are not compared
    found, [_, line] = _check(building, columns, tolerance=1.0)
    assert found == [] and 200 < int(line.split(' mismatch(es) in ')[1].split()[0]) < 431
    # Each counter, with the length of a timestep more in one of them. In the two of the hours out of the applicability
    # limits, the others are then wrong too, or both of them count
    for name in COUNTERS:
        column = ('EMS', f'{name}_{ZONE}', 'H')
        wrong = columns[column].copy()
        row = int(np.flatnonzero(wrong[1:] == 0)[0]) + 1
        wrong[row] = 1 / 6
        found, _ = _check(building, {**columns, column: wrong})
        assert found and {position for position, _ in found} == {row}, name
        assert name in {counter for _, counter in found} or 'Non Applicable' in name
    # The hours of discomfort counted from 1 K above the cooling setpoint (a program changed by hand)
    temperature = columns[('BLOCK1:ZONE1', 'Zone Operative Temperature', 'C')]
    upper = columns[('EMS', f'Adaptive Cooling Setpoint Temperature_No Tolerance_{ZONE}', 'C')]
    lower = columns[('EMS', f'Adaptive Heating Setpoint Temperature_No Tolerance_{ZONE}', 'C')]
    before = np.r_[22.0, temperature[:-1]]
    column = ('EMS', f'Comfortable Hours_No Applicability_{ZONE}', 'H')
    shifted = np.where((before <= upper + 1) & (before >= lower), 1 / 6, 0)
    found, _ = _check(building, {**columns, column: shifted})
    assert [row for row, _ in found] == np.flatnonzero((before > upper) & (before <= upper + 1)).tolist() and found


def test_the_hour_counters_that_are_not_checked(building, monkeypatch):
    columns = _counted(building, days=3)
    others = {column: values for column, values in columns.items() if 'Hours' not in column[1]}
    # Without the outputs of the counters there is nothing to say
    assert _check(building, others) == ([], [])
    # With some of them, those
    some = {**others, ('EMS', f'Occupied Hours_{ZONE}', 'H'): columns[('EMS', f'Occupied Hours_{ZONE}', 'H')]}
    found, lines = _check(building, some)
    assert found == [] and '0 mismatch(es) in 431 timesteps' in lines[1]
    # Without what they depend on, or at another frequency
    for absent in list(others):
        found, lines = _check(building, {column: values for column, values in columns.items() if column != absent})
        assert found == [] and len(lines) == 2 and verification._NOT_CHECKED.search(lines[1]), absent
    found, [line] = _check(building, columns, 'Hourly')
    assert found == [] and line == '  Not checked: the hour counters need the outputs at timestep frequency.'
    monkeypatch.setattr('accim.sim.ems.previous_accis.accis_kind', lambda model: 'an earlier version of accim')
    found, [line] = _check(building, columns)
    assert found == [] and verification._NOT_CHECKED.search(line)


def test_a_zone_beyond_its_setpoint_with_its_hvac_system_off(tmp_path, monkeypatch, capsys):
    # The criterion of check 1 is the system on (the author, 2026-11-13), so a model whose HVAC system never worked
    # had no timestep in it, and passed
    _add_accis(tmp_path, 'timestep', None, comfort_standard=[1], category=[2], comfort_mode=[3])
    timestamps = _timestamps(begin='07/01', days=1)
    columns = _zone_columns(len(timestamps))
    line = "  '{}': {} setpoint with its HVAC system off in {} of 144 timesteps (up to {} K)."
    last = 'A zone was beyond the setpoint of its thermostat with its HVAC system off (check 1, above).'
    result, _ = _verify_outputs(monkeypatch, tmp_path, {'Timestep': (timestamps, columns)})
    output = capsys.readouterr().out
    assert result.attrs['setpoints_not_met'].empty and 'HVAC system off' not in output
    # Zone 1 above its cooling setpoint (27 °C) from 12:10 to 14:00 without cooling, and zone 2 below its heating one
    # (20 °C) in two timesteps without heating, and in another one with it
    columns[('BLOCK1:ZONE1', 'Zone Operative Temperature', 'C')][72:84] = np.linspace(28, 31, 12)
    columns[('BLOCK1:ZONE2', 'Zone Operative Temperature', 'C')][[3, 4, 5]] = 19.0, 18.8, 19.5
    columns[('BLOCK1:ZONE2 VRF INDOOR UNIT DX HEATING COIL', 'Heating Coil Heating Rate', 'W')][5] = 500
    result, _ = _verify_outputs(monkeypatch, tmp_path, {'Timestep': (timestamps, columns)})
    output = capsys.readouterr().out
    assert line.format('Block1_Zone1', 'above its cooling', 12, '4.0') in output
    assert line.format('Block1_Zone2', 'below its heating', 2, '1.2') in output
    assert output.count('with its HVAC system off in') == 2 and last in output
    # They are not rows of the tables, which stay as they were
    assert result.empty and result.attrs['setpoints_not_met']['check'].tolist() == ['Check1_Heating']
    # Only with the coils that the EMS reads, those of the VRF systems of accim: a zone with an existing HVAC system can
    # have other equipment than the coil found by its name
    others = {column: values for column, values in columns.items() if 'ZONE1 VRF' not in column[0]}
    ptac = _zone_columns(len(timestamps), keys=('BLOCK1:ZONE1',), coils='PTAC')
    others.update({column: values for column, values in ptac.items() if column[0].startswith('BLOCK1:ZONE1 PTAC')})
    assert len(others) == len(columns)
    _verify_outputs(monkeypatch, tmp_path, {'Timestep': (timestamps, others)})
    output = capsys.readouterr().out
    assert ("'Block1_Zone1' Check1_Cooling (cooled and above its cooling setpoint by more than 0.1 °C): 0 of "
            "144") in output
    assert output.count('with its HVAC system off in') == 1 and line.format(
        'Block1_Zone2', 'below its heating', 2, '1.2') in output


def test_a_simulation_that_did_not_end(tmp_path, monkeypatch, capsys):
    _add_accis(tmp_path, 'timestep', None, comfort_standard=[1], category=[2], comfort_mode=[3])
    timestamps = _timestamps(begin='07/01', days=1)
    frames = {'Timestep': (timestamps, _zone_columns(len(timestamps)))}

    def verify(end):
        (tmp_path / 'run.eso').write_bytes(b'Program Version\r\nEnd of Data Dictionary\r\n' + b'7,26.5\r\n' * 300 + end)
        result, messages = _verify_outputs(monkeypatch, tmp_path, frames)
        return ([line for line in result.attrs['not_checked'] if 'did not end' in line],
                [message for message in messages if 'did not end' in message], capsys.readouterr().out)

    assert verify(b'End of Data\r\n Number of Records Written=         300\r\n')[:2] == ([], [])
    lines, messages, output = verify(b'')
    text = ("The simulation did not end: its ESO file lacks 'End of Data', the last line of those of EnergyPlus. Only "
            "its outputs until 07/01  24:00:00 are verified. Look at its .err file.")
    assert messages == [text] and lines == [f'Not checked: the rest of the run period. {text}']
    assert lines[0] in output and 'All checks passed' not in output
    # The class with checks 1 and 2 says it too
    with pytest.warns(UserWarning, match='The simulation did not end'):
        verifier = verification.AccimSimulationVerifier(str(tmp_path / 'run.eso'),
                                                        str(next(tmp_path.glob('TestModel[[]*.idf'))))
    assert verifier.summary.splitlines()[0] == lines[0]
    # Without the file there is nothing to say of it
    (tmp_path / 'run.eso').unlink()
    result, messages = _verify_outputs(monkeypatch, tmp_path, frames)
    assert not [message for message in [*messages, *result.attrs['not_checked']] if 'did not end' in message]


@needs_energyplus
def test_the_hour_counters_of_a_simulation_and_an_hvac_system_that_is_off(tmp_path, capsys):
    # Two days of July in Seville in mixed mode
    from accim.sim.ems.programs import get_program_lines, set_program_lines

    model = _add_accis(tmp_path, 'timestep', None, script_type='vrf_mm', comfort_standard=[1], category=[2],
                       comfort_mode=[3], hvac_mode=[2], ventilation_control=[0])

    def verify():
        eso, path = _run_energyplus(tmp_path, model, (7, 1), (7, 2))
        capsys.readouterr()
        result = verification.verify_accim_simulation(str(eso), str(path), eplus_install_dir=str(_energyplus()))
        return result, capsys.readouterr().out

    result, output = verify()
    assert result.empty and result.attrs['compared'] and result.attrs['not_checked'] == []
    assert output.count('Check6_HourCounters') == 2 and output.count(': 0 mismatch(es) in 287 timesteps') >= 2
    assert 'HVAC system off' not in output
    # The VRF systems are never available, and the discomfort of a zone does not count the heat
    model.newidfobject('Schedule:Constant', Name='Never on', Hourly_Value=0)
    for unit in model.idfobjects['ZoneHVAC:TerminalUnit:VariableRefrigerantFlow']:
        unit.Terminal_Unit_Availability_Schedule = 'Never on'
    program = model.getobject('EnergyManagementSystem:Program', f'CountHoursNoApp_{ZONE}')
    lines = get_program_lines(program)
    changed = [line.replace('<= ACSTnoTol', '<= ACSTnoTol+50') for line in lines]
    assert changed != lines
    set_program_lines(program, changed)
    result, output = verify()
    assert 'above its cooling setpoint with its HVAC system off in ' in output
    assert set(result['check']) == {'Check6_HourCounters'} and set(result['zone_or_window']) == {ZONE}
