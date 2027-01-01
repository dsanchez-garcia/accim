"""Tests for check 7 of :func:`accim.utils.verification.verify_accim_simulation` (since 2027-01-01): the schedules of
the setpoints of the thermostats, which the HVAC systems follow, have what the EMS programs of each zone give them, and
the setpoints of the limiter of the drift are its targets within its limits; and for what check 2 says of the
ventilation setpoint and of the minimum outdoor temperature, which the windows follow.

Until then, no check looked at any of them: a model whose program did not write the cooling setpoint of a zone passed,
and in ten days of July in Golden that zone was up to 26 K warmer (47.1 instead of 20.9 °C)."""
import warnings

import numpy as np
import pytest

from accim.utils import verification

from .test_verification import EPW, ZONES, _add_accis, _energyplus, _frame, _run_energyplus, _timestamps

needs_energyplus = pytest.mark.skipif(_energyplus() is None or not EPW.exists(),
                                      reason='needs EnergyPlus 25.1 and the sample files of the repository')
ZONE = ZONES[0]
ROWS = 144
#: The timesteps of a day with occupants, and those of them in which the programs of the zone open its windows
OCCUPIED, VENTILATED = slice(48, 108), slice(60, 80)


@pytest.fixture(scope='module')
def mixed_mode(tmp_path_factory):
    """The sample model in mixed mode (INT EN16798, category II, comfort mode 3, tolerance 0.1)."""
    return _add_accis(tmp_path_factory.mktemp('mixed_mode'), 'timestep', None, script_type='vrf_mm',
                      comfort_standard=[1], category=[2], comfort_mode=[3], hvac_mode=[2], ventilation_control=[0])


@pytest.fixture(scope='module')
def air_conditioned(tmp_path_factory):
    """The sample model with full air-conditioning."""
    return _add_accis(tmp_path_factory.mktemp('air_conditioned'), 'timestep', None, comfort_standard=[1], category=[2],
                      comfort_mode=[3])


@pytest.fixture
def inputs(request):
    """Change the inputs of a zone of a model, which has its own again at the end of the test (None: without it)."""
    from accim.sim.ems.programs import get_program_lines, set_program_lines

    changed = []

    def change(building, **values):
        program = building.getobject('EnergyManagementSystem:Program', f'SetInputData_{ZONE}')
        lines = get_program_lines(program)
        changed.append((program, lines))
        kept = [line for line in lines if line.split()[1] not in values]
        set_program_lines(program, kept + [f'set {name} = {value}' for name, value in values.items()
                                           if value is not None])

    yield change
    for program, lines in reversed(changed):
        set_program_lines(program, lines)


def _mixed_mode_outputs(mode):
    """The outputs of a day of the zone in mixed mode, with what its thermostat gets in each HVAC mode."""
    hours = np.arange(1, ROWS + 1) / 6
    heating, cooling = 20 + hours / 24, 26 + hours / 24
    occupants, ventilation = np.zeros(ROWS), np.zeros(ROWS)
    occupants[OCCUPIED] = 2
    schedules = {'AHST': np.full(ROWS, -100.0), 'ACST': np.full(ROWS, 100.0)}
    if mode != 1:
        schedules['AHST'][OCCUPIED], schedules['ACST'][OCCUPIED] = heating[OCCUPIED], cooling[OCCUPIED]
    if mode == 2:
        # The thermostat keeps the setpoints that it had
        ventilation[VENTILATED] = 1 / 6
        schedules['AHST'][VENTILATED], schedules['ACST'][VENTILATED] = heating[59], cooling[59]
    return {(f'AHST_SCH_{ZONE.upper()}', 'Schedule Value', ''): schedules['AHST'],
            (f'ACST_SCH_{ZONE.upper()}', 'Schedule Value', ''): schedules['ACST'],
            ('EMS', f'Adaptive Heating Setpoint Temperature_{ZONE}', 'C'): heating,
            ('EMS', f'Adaptive Cooling Setpoint Temperature_{ZONE}', 'C'): cooling,
            ('EMS', f'People Occupant Count_{ZONE}', ''): occupants,
            ('EMS', f'Ventilation Hours_{ZONE}', 'H'): ventilation}


def _check(building, columns, frequency='Timestep', timestamps=None):
    """The timesteps (their positions) and checks of the mismatches of the zone, and the lines about it."""
    timestamps = timestamps or _timestamps(begin='07/01', days=1)
    mismatches, lines = verification._thermostat_mismatches(
        building, {frequency: _frame(timestamps, columns)}, 1e-3)
    ends = [timestamp.strip() for timestamp in timestamps]
    return ([(ends.index(row['timestep']), row['check'], row['value_found'], row['value_expected'])
             for row in mismatches if row['zone_or_window'] == ZONE], [line for line in lines if f"'{ZONE}'" in line])


@pytest.mark.parametrize('mode, compared', [(0, ROWS), (1, ROWS), (2, ROWS - 20)])
def test_the_thermostats_in_mixed_mode(mixed_mode, inputs, mode, compared):
    inputs(mixed_mode, HVACmode=mode)
    columns = _mixed_mode_outputs(mode)
    heating, cooling = list(columns)[:2]
    found, lines = _check(mixed_mode, columns)
    assert found == [] and len(lines) == 2
    assert all(f': 0 mismatch(es) in {compared} timesteps' in line for line in lines)
    assert all(('the 20 in which its program opens the windows are not compared' in line) == (mode == 2)
               for line in lines)
    # Another setpoint with occupants, and one without them
    columns[cooling][50] += 0.5
    columns[heating][10] = 20
    found, _ = _check(mixed_mode, columns)
    expected = 100 if mode == 1 else 26 + 51 / 6 / 24
    assert found == [(10, 'Check7_AHST_Sch', 20, -100),
                     (50, 'Check7_ACST_Sch', pytest.approx(expected + 0.5), pytest.approx(expected))]
    # The cooling setpoint is never written: that of the timesteps without occupants stays
    columns = _mixed_mode_outputs(mode)
    columns[cooling][:] = 100
    found, _ = _check(mixed_mode, columns)
    assert len(found) == {0: 60, 1: 0, 2: 40}[mode] and {check for _, check, *_ in found} <= {'Check7_ACST_Sch'}


def test_the_thermostats_with_full_air_conditioning(air_conditioned):
    # The thermostats get the setpoints without the rounding of the outputs (the finding RES-13 of the review of accim
    # 1.2.0: with setpoint_accuracy=1, 28.8 °C where the output says 28), so the check is with those without the
    # tolerance, of 0.1 °C: 28.9 and 21.9 °C
    columns = {(f'AHST_SCH_{ZONE.upper()}', 'Schedule Value', ''): np.full(ROWS, 22.0),
               (f'ACST_SCH_{ZONE.upper()}', 'Schedule Value', ''): np.full(ROWS, 28.8),
               ('EMS', f'Adaptive Heating Setpoint Temperature_{ZONE}', 'C'): np.full(ROWS, 23.0),
               ('EMS', f'Adaptive Cooling Setpoint Temperature_{ZONE}', 'C'): np.full(ROWS, 28.0),
               ('EMS', f'Adaptive Heating Setpoint Temperature_No Tolerance_{ZONE}', 'C'): np.full(ROWS, 21.9),
               ('EMS', f'Adaptive Cooling Setpoint Temperature_No Tolerance_{ZONE}', 'C'): np.full(ROWS, 28.9)}
    found, lines = _check(air_conditioned, columns)
    assert found == [] and len(lines) == 2 and all(f'0 mismatch(es) in {ROWS} timesteps' in line for line in lines)
    columns[(f'ACST_SCH_{ZONE.upper()}', 'Schedule Value', '')][7] = 29.3
    assert _check(air_conditioned, columns)[0] == [(7, 'Check7_ACST_Sch', 29.3, 28.8)]
    # Hourly too, since they do not depend on the occupants
    hourly = {column: values[:24] for column, values in columns.items()}
    found, lines = _check(air_conditioned, hourly, 'Hourly', _timestamps(begin='07/01', days=1, timesteps_per_hour=1))
    assert found == [(7, 'Check7_ACST_Sch', 29.3, 28.8)] and '1 mismatch(es) in 24 timesteps' in lines[1]


def test_the_thermostats_that_are_not_checked(mixed_mode, inputs, monkeypatch):
    def not_checked(columns, *arguments):
        found, lines = _check(mixed_mode, columns, *arguments)
        assert found == []
        return [line for line in lines if verification._NOT_CHECKED.search(line)]

    # The outputs that each HVAC mode needs
    inputs(mixed_mode, HVACmode=2)
    columns = _mixed_mode_outputs(2)
    schedule, output, occupants, ventilation = (list(columns)[n] for n in (1, 3, 4, 5))
    for absent, lines in ((schedule, 1), (output, 1), (occupants, 2), (ventilation, 2)):
        less = {column: values for column, values in columns.items() if column != absent}
        assert len(not_checked(less)) == lines, absent
        assert absent[1] in not_checked(less)[0] or absent[0] in not_checked(less)[0].upper()
    inputs(mixed_mode, HVACmode=0)
    assert not_checked({column: values for column, values in _mixed_mode_outputs(0).items()
                        if column != ventilation}) == []
    # Hourly outputs, which do not say in which timesteps the zone is occupied: only HVAC mode 1
    hours = _timestamps(begin='07/01', days=1, timesteps_per_hour=1)
    for mode, lines in ((0, 1), (1, 0), (2, 1)):
        inputs(mixed_mode, HVACmode=mode)
        columns = {column: values[:24] for column, values in _mixed_mode_outputs(mode).items()}
        assert len(not_checked(columns, 'Hourly', hours)) == lines
    # No schedules at all, a model without the ACCIS, and that of an earlier version of accim, whose programs are others
    other = _frame(hours, {('Environment', 'Site Wind Speed', 'm/s'): np.zeros(24)})
    mismatches, [line] = verification._thermostat_mismatches(mixed_mode, {'Hourly': other}, 1e-3)
    assert mismatches == [] and line.startswith('  Not checked: no setpoints of the thermostats')
    monkeypatch.setattr('accim.sim.ems.previous_accis.accis_kind', lambda building: 'an earlier version of accim')
    mismatches, [line] = verification._thermostat_mismatches(mixed_mode, {'Hourly': other}, 1e-3)
    assert mismatches == [] and line.startswith('  Not checked: the model has the ACCIS of an earlier version')
    monkeypatch.setattr('accim.sim.ems.inputs.input_programs', lambda building: {})
    assert verification._thermostat_mismatches(mixed_mode, {'Hourly': other}, 1e-3) == ([], [])


def test_the_thermostats_on_a_design_day_of_the_run_period(mixed_mode, inputs):
    # A day of the run period of the type of a design day (RunPeriodControl:SpecialDays): the zones of mixed mode have
    # their setpoints, occupied or not, in every HVAC mode
    days = mixed_mode.newidfobject('RunPeriodControl:SpecialDays', Name='Design day', Start_Date='7/1', Duration=1,
                                   Special_Day_Type='SummerDesignDay')
    try:
        for mode in (0, 1, 2):
            inputs(mixed_mode, HVACmode=mode)
            columns = _mixed_mode_outputs(0)
            heating, cooling, heating_output, cooling_output = list(columns)[:4]
            columns[heating], columns[cooling] = columns[heating_output], columns[cooling_output]
            # Without the output that tells those days, the timesteps without occupants are not compared
            found, lines = _check(mixed_mode, columns)
            assert found == [] and all('the model has design days in its run period' in line for line in lines)
            assert all(f' in {0 if mode == 1 else 60} timesteps' in line for line in lines) or mode == 1
            columns[('ACCIS DESIGN DAYS', 'Schedule Value', '')] = np.ones(ROWS)
            found, lines = _check(mixed_mode, columns)
            assert found == [] and all(f': 0 mismatch(es) in {ROWS} timesteps' in line for line in lines)
            columns[heating] = np.where(np.arange(ROWS) == 5, -100, columns[heating])
            assert [(row, check) for row, check, *_ in _check(mixed_mode, columns)[0]] == [(5, 'Check7_AHST_Sch')]
    finally:
        mixed_mode.removeidfobject(days)


@pytest.mark.parametrize('arguments', [{'hvac_off_with_windows_open': True}, {'mixed_mode_control': 'rule'}])
def test_the_thermostats_without_setpoints_with_the_windows_open_are_those_of_check_2(tmp_path, arguments, inputs):
    building = _add_accis(tmp_path, 'timestep', {'Block1:Zone1': arguments}, script_type='vrf_mm', comfort_standard=[1],
                          category=[2], comfort_mode=[3], hvac_mode=[2], ventilation_control=[0])
    found, lines = _check(building, _mixed_mode_outputs(2))
    assert found == [] and lines == [f"  '{ZONE}': in check 2 (Check2_NoSetpoints and Check2_SetpointsBack)."]
    # In another HVAC mode, in which check 2 does not look at them, here
    inputs(building, HVACmode=0)
    found, lines = _check(building, _mixed_mode_outputs(0))
    assert found == [] and len(lines) == 2 and all(f'0 mismatch(es) in {ROWS} timesteps' in line for line in lines)


def _drift_outputs(first_timestep=False, **changes):
    """Four days, hourly timesteps, with occupants from 9 to 18 h on the first, the second and the fourth one, at 24,
    26, 30 and 22 °C, with the limiter of the drift (the rate, 0.5 K/day, and alpha_indoor 0.8); and in the first
    timestep of all with first_timestep."""
    day = np.repeat(np.arange(4), 24)
    values = {'target_heating': np.array([20, 21.2, 23, 20.0]), 'target_cooling': np.array([27, 27, 26, 29.0]),
              # Within 0.5 K of those of the last day with occupants: on the fourth day, of the second one
              'heating': np.array([20, 20.5, 21, 20.0]), 'cooling': np.array([27, 27, 26.5, 27.5]),
              # 0.2·26 + 0.8·24 = 24.4; the third day, without occupants, does not change it
              'mean': np.array([0, 24, 24.4, 24.4])}
    values.update(changes)
    occupants = np.where((np.arange(96) % 24 >= 8) & (np.arange(96) % 24 < 18) & (day != 2), 2, 0)
    occupants[0] = 2 if first_timestep else 0
    names = {'target_heating': 'DriftTargetAHST', 'target_cooling': 'DriftTargetACST', 'mean': 'T_rm_in'}
    columns = {('EMS', f'{name}_{ZONE}', 'C'): values[key][day] for key, name in names.items()}
    for setpoint, side, key in (('AHST', 'Heating', 'heating'), ('ACST', 'Cooling', 'cooling')):
        columns[('EMS', f'DriftApplied{setpoint}_{ZONE}', 'C')] = values[key][day]
        columns[('EMS', f'Adaptive {side} Setpoint Temperature_No Tolerance_{ZONE}', 'C')] = values.get(
            f'{key}_no_tolerance', values[key])[day]
    columns[('EMS', f'People Occupant Count_{ZONE}', '')] = occupants
    columns[('BLOCK1:ZONE1', 'Zone Operative Temperature', 'C')] = np.array([24, 26, 30, 22.0])[day]
    return columns


def test_the_setpoints_of_the_limiter_of_the_drift(air_conditioned, inputs):
    timestamps = _timestamps(begin='07/01', days=4, timesteps_per_hour=1)
    limiter = dict(DriftMode=1, MaxDriftRate=0.5, AlphaIndoor=0.8, DeltaCool=1.0, DeltaHeat=1.0)

    def check(columns):
        mismatches, lines = verification._drift_mismatches(
            air_conditioned, {'Timestep': _frame(timestamps, columns)}, 1e-6)
        assert {row['zone_or_window'] for row in mismatches} <= {ZONE}
        return sorted({(row['check'][len('Check7_'):], row['timestep'][:5]) for row in mismatches}), lines

    assert check(_drift_outputs()) == ([], [])
    inputs(air_conditioned, **limiter)
    found, lines = check(_drift_outputs())
    assert found == [] and len(lines) == 4 and all('0 mismatch(es) in 96 timesteps' in line for line in lines[1:])
    # The heating setpoint is limited in the 10 occupied hours of the second day, and the cooling one in those of the
    # fourth one
    assert all(line.endswith('; limited in 10 with occupants') for line in lines[2:])
    # A limiter with twice the rate, and one that forgets a day without occupants (the state is then that of the third
    # day, 21 °C: 20.5 °C on the fourth one)
    assert check(_drift_outputs(heating_no_tolerance=np.array([20, 21, 21.5, 20])))[0] == [
        ('AHSTnoTol', '07/02'), ('AHSTnoTol', '07/03')]
    assert check(_drift_outputs(heating_no_tolerance=np.array([20, 20.5, 21, 20.5])))[0] == [('AHSTnoTol', '07/04')]
    assert check(_drift_outputs(mean=np.array([0, 24, 24.4, 25.52])))[0] == [('T_rm_in', '07/04')]
    # With the minimum and the maximum of the setpoints, which bound those without the tolerance after the limiter
    inputs(air_conditioned, AHSTmin=20.7, ACSTmax=27.2)
    bounded = dict(heating_no_tolerance=np.array([20.7, 20.7, 21, 20.7]),
                   cooling_no_tolerance=np.array([27, 27, 26.5, 27.2]))
    assert check(_drift_outputs(**bounded))[0] == []
    assert check(_drift_outputs())[0] == [('ACSTnoTol', '07/04'), ('AHSTnoTol', '07/01'), ('AHSTnoTol', '07/02'),
                                          ('AHSTnoTol', '07/04')]
    # The window: 1 K around the running mean of the operative temperature, since the second day
    inputs(air_conditioned, **dict(limiter, DriftMode=2), AHSTmin=None, ACSTmax=None)
    window = dict(heating=np.array([20, 23, 23.4, 23.4]), cooling=np.array([27, 25, 25.4, 25.4]))
    assert check(_drift_outputs(**window))[0] == []
    assert check(_drift_outputs())[0] == [(f'{setpoint}noTol', f'07/0{day}') for setpoint in ('ACST', 'AHST')
                                          for day in (2, 3, 4)]
    # Where it leaves less than twice the tolerance of 0.1 °C between both setpoints (nothing on the second day, with
    # the comfort band above it, and 0.1 °C on the fourth one), those without the tolerance are at it from the middle,
    # which the thermostats get since 2027-01-01
    narrow = dict(target_heating=np.array([20, 25.5, 23, 16]), target_cooling=np.array([27, 32, 26, 23.5]),
                  heating=np.array([20, 25, 23.4, 23.4]), cooling=np.array([27, 25, 25.4, 23.5]))
    assert check(_drift_outputs(**narrow))[0] == [(f'{setpoint}noTol', f'07/0{day}') for setpoint in ('ACST', 'AHST')
                                                  for day in (2, 4)]
    assert check(_drift_outputs(**narrow, heating_no_tolerance=np.array([20, 24.9, 23.4, 23.35]),
                                cooling_no_tolerance=np.array([27, 25.1, 25.4, 23.55])))[0] == []
    # ... and since the first one with its start: 23, 0.2·24 + 0.8·23 = 23.2, and 0.2·26 + 0.8·23.2 = 23.76 °C
    inputs(air_conditioned, **dict(limiter, DriftMode=2), InitTrmIn=23)
    start = dict(heating=np.array([22, 22.2, 23, 22.76]), cooling=np.array([24, 24.2, 24.76, 24.76]),
                 mean=np.array([23, 23.2, 23.76, 23.76]))
    assert check(_drift_outputs(**start))[0] == []
    # With occupants in the first timestep of the environment, the EMS reads then a temperature of before it, which is
    # not in the outputs: only the running mean of the second day is unknown, and the limits are those of the EMS
    inputs(air_conditioned, **dict(limiter, DriftMode=2), InitTrmIn=None)
    found, lines = check(_drift_outputs(first_timestep=True, **window))
    assert found == [] and 'in 72 timesteps; that of the day after the first one is not compared' in lines[1]
    assert all('0 mismatch(es) in 96 timesteps' in line for line in lines[2:])
    # ... so a defect of a later day is found, of the running mean or of the setpoints that follow it
    wrong_mean = dict(heating=np.array([20, 23, 23.4, 23]), cooling=np.array([27, 25, 25.4, 25]),
                      mean=np.array([0, 24, 24.4, 24]))
    assert check(_drift_outputs(first_timestep=True, **wrong_mean))[0] == [('T_rm_in', '07/04')]
    wrong_setpoint = dict(window, heating_no_tolerance=np.array([20, 23, 23, 23.4]))
    assert check(_drift_outputs(first_timestep=True, **wrong_setpoint))[0] == [('AHSTnoTol', '07/03')]
    # Without its outputs, or at timestep frequency
    less = {column: values for column, values in _drift_outputs().items() if 'DriftApplied' not in column[1]}
    mismatches, lines = verification._drift_mismatches(air_conditioned, {'Timestep': _frame(timestamps, less)}, 1e-6)
    assert mismatches == [] and verification._NOT_CHECKED.search(lines[1]) and len(lines) == 2
    mismatches, [line] = verification._drift_mismatches(air_conditioned, {'Hourly': _frame(timestamps, less)}, 1e-6)
    assert mismatches == [] and line.startswith('  Not checked: ')


@pytest.mark.parametrize('values, ventilation', [
    # The heating setpoint with the ventilation controls 1 and 3
    (dict(VentCtrl=1), [20]), (dict(VentCtrl=3), [20]),
    # The comfort temperature, or the middle of the setpoints
    (dict(VentCtrl=0), [23.7, 23.5]), (dict(VentCtrl=2), [23.7, 23.5]), (dict(VentCtrl=4), [23.7, 23.5]),
    # Also 22.5 °C, in the hours without cooling of some static setpoints; always the middle with the static setpoints
    # of the comfort modes below 1 and with the comfort standards without a comfort temperature
    (dict(VentCtrl=0, ComfMod=1), [23.7, 23.5, 22.5]), (dict(VentCtrl=0, ComfStand=0, ComfMod=0), [23.5, 22.5]),
    (dict(VentCtrl=0, ComfMod=0), [23.5]), (dict(VentCtrl=0, ComfStand=4), [23.5]),
])
def test_what_the_windows_of_a_zone_follow(mixed_mode, inputs, values, ventilation):
    def outputs(setpoint, minimum):
        temperatures = {'Adaptive Heating Setpoint Temperature': 20, 'Adaptive Cooling Setpoint Temperature': 27,
                        'Comfort Temperature': 23.7, 'Ventilation Setpoint Temperature': setpoint,
                        'Minimum Outdoor Temperature for ventilation': minimum}
        return {('EMS', f'{name}_{ZONE}', 'C'): np.full(ROWS, float(value)) for name, value in temperatures.items()}

    def check(*arguments):
        mismatches, lines = verification._ventilation_setpoint_mismatches(
            mixed_mode, {'Timestep': _frame(_timestamps(begin='07/01', days=1), outputs(*arguments))}, 1e-3)
        return [row['check'] for row in mismatches], [line for line in lines if f"'{ZONE}'" in line]

    inputs(mixed_mode, HVACmode=2, VSToffset=0.3, MinOToffset=5, **values)
    for setpoint in (20, 22.5, 23.5, 23.7, 24.4):
        found, lines = check(setpoint + 0.3, 15)
        assert found == ([] if setpoint in ventilation else ['Check2_VentilationSetpoint'] * ROWS), setpoint
        assert len(lines) == 2 and all(f'mismatch(es) in {ROWS} timesteps' in line for line in lines)
    assert check(ventilation[0] + 0.3, 20)[0] == ['Check2_MinimumOutdoorTemperature'] * ROWS
    # Not in the zones with full air-conditioning, whose windows stay closed
    inputs(mixed_mode, HVACmode=0)
    assert check(0, 0) == ([], [])


def _ventilation_check(building, setpoint, heating, cooling, comfort):
    """The timesteps with a mismatch of the ventilation setpoint of the zone (of a day, with an offset of 0.3 °C), and
    the notes of the summary."""
    temperatures = {'Adaptive Heating Setpoint Temperature': heating, 'Adaptive Cooling Setpoint Temperature': cooling,
                    'Comfort Temperature': comfort, 'Ventilation Setpoint Temperature': setpoint + 0.3,
                    'Minimum Outdoor Temperature for ventilation': heating - 5}
    columns = {('EMS', f'{name}_{ZONE}', 'C'): np.full(ROWS, float(value)) for name, value in temperatures.items()}
    mismatches, lines = verification._ventilation_setpoint_mismatches(
        building, {'Timestep': _frame(_timestamps(begin='07/01', days=1), columns)}, 1e-3)
    assert {row['check'] for row in mismatches} <= {'Check2_VentilationSetpoint'}
    return len(mismatches), [line for line in lines if line.startswith('  Note: ')]


@pytest.mark.parametrize('heating, comfort, right, wrong', [
    (22.4, 25, [22.5, 25], [24.9, 20]), (22.4, 16.6, [22.5, 24.9], [24, 20]), (22.5, 16.6, [22.5, 25], [24]),
    (23.1, 16.6, [25.6], [22.5, 23.1, 24.25])])
def test_the_ventilation_setpoint_of_the_hours_without_cooling(mixed_mode, inputs, heating, comfort, right, wrong):
    # The comfort mode 1 of INT EN16798 from 7 to 15 h out of its limits (20 and 50 °C, and a ventilation setpoint of
    # 22.5 °C), with a minimum and no maximum: 2.5 °C above the heating setpoint where 22.5 °C, or the comfort
    # temperature (the check does not know which of them SetVST gives), is not above it
    from accim.sim.ems.programs import add_program
    from accim.sim.ems.setpoint_limits import ventilation_program_lines

    inputs(mixed_mode, HVACmode=2, VSToffset=0.3, MinOToffset=5, AHSTmin=heating - 0.1, ComfMod=1)
    add_program(mixed_mode, f'ApplyLimitsVST_{ZONE}', ventilation_program_lines())
    try:
        for setpoint in right + wrong:
            expected = ROWS * (setpoint in wrong), []
            assert _ventilation_check(mixed_mode, setpoint, heating, 50, comfort) == expected, setpoint
    finally:
        mixed_mode.removeidfobject(mixed_mode.getobject('EnergyManagementSystem:Program', f'ApplyLimitsVST_{ZONE}'))


@pytest.mark.parametrize('values, comfort, cooling, ventilation', [
    # The comfort temperature is above the cooling setpoint, on it (EnergyPlus decides with more digits than those of
    # the outputs), and between both setpoints
    (dict(VentCtrl=0), 23.7, 23, [21.5]), (dict(VentCtrl=4), 23.7, 23, [21.5]),
    (dict(VentCtrl=0), 23, 23, [21.5, 23]), (dict(VentCtrl=0), 22.9, 23, [21.5, 22.9]),
    # Below the heating setpoint
    (dict(VentCtrl=2), 19, 23, [21.5]),
    # The 22.5 °C of the hours without cooling of ESP CTE, and the heating setpoint of the ventilation control 1
    (dict(VentCtrl=0, ComfStand=0, ComfMod=0), 19, 22, [21]), (dict(VentCtrl=1), 23.7, 23, [20])])
def test_the_ventilation_setpoint_of_a_zone_with_limits(mixed_mode, inputs, values, comfort, cooling, ventilation):
    # Until 2027-01-01, the check took any of the setpoints of SetVST for right, also in the zones whose program
    # ApplyLimitsVST gives the middle of both setpoints instead: a model that did not run it passed
    from accim.sim.ems.programs import add_program
    from accim.sim.ems.setpoint_limits import ventilation_program_lines

    def check(setpoint):
        return _ventilation_check(mixed_mode, setpoint, 20, cooling, comfort)

    inputs(mixed_mode, HVACmode=2, VSToffset=0.3, MinOToffset=5, ACSTmax=cooling + 0.1, **values)
    setpoints = {20, 21, 21.5, 22.5, comfort, cooling}
    add_program(mixed_mode, f'ApplyLimitsVST_{ZONE}', ventilation_program_lines())
    try:
        assert all(check(setpoint) == (0 if setpoint in ventilation else ROWS, []) for setpoint in setpoints)
    finally:
        mixed_mode.removeidfobject(mixed_mode.getobject('EnergyManagementSystem:Program', f'ApplyLimitsVST_{ZONE}'))
    if values['VentCtrl'] == 1:
        assert check(20) == (0, [])
        return
    # A model made before that program: what SetVST gives it is right, and a note says that its windows do not follow
    # the limits
    found, notes = check(22.5 if values.get('ComfStand') == 0 else comfort)
    assert found == 0 and len(notes) == (0 if comfort in (22.9, 23) else 1)
    assert all(f"in {ROWS} timestep(s), the ventilation setpoint of the zone '{ZONE}' is not between its setpoints"
               in note for note in notes)


def _verify(tmp_path, building, capsys, **arguments):
    eso, model = _run_energyplus(tmp_path, building, (7, 1), (7, 2))
    capsys.readouterr()
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        result = verification.verify_accim_simulation(str(eso), str(model), eplus_install_dir=str(_energyplus()),
                                                      **arguments)
    return result, capsys.readouterr().out


def _without(building, program, line):
    """Take a line out of an EMS program."""
    from accim.sim.ems.programs import get_program_lines, set_program_lines

    program = building.getobject('EnergyManagementSystem:Program', program)
    lines = get_program_lines(program)
    assert line in lines
    set_program_lines(program, [other for other in lines if other != line])


@needs_energyplus
def test_the_thermostats_of_a_simulation_in_mixed_mode(tmp_path, capsys):
    # Two days of July in Seville: the first zone in HVAC mode 0, and the second one in HVAC mode 2
    building = _add_accis(tmp_path, 'timestep', {'Block1:Zone1': {'hvac_mode': 0}}, script_type='vrf_mm',
                          comfort_standard=[1], category=[2], comfort_mode=[3], hvac_mode=[2], ventilation_control=[0])
    result, output = _verify(tmp_path, building, capsys)
    assert result.empty and result.attrs['compared'] and result.attrs['not_checked'] == []
    assert output.count('Check7_') == 4 and output.count('Check2_VentilationSetpoint') == 1
    # The program of each zone does not write its cooling setpoint: until 2027-01-01, no check said it
    for zone in ZONES:
        _without(building, f'ApplyAST_{zone}', f'set ACST_Act_{zone} = roundedACST')
    result, _ = _verify(tmp_path, building, capsys, epw=str(EPW))
    assert set(result['check']) == {'Check7_ACST_Sch'} and set(result['zone_or_window']) == set(ZONES)
    assert set(result['value_found']) == {100.0} and len(result) > 100


@needs_energyplus
def test_the_ventilation_setpoint_of_a_simulation_with_a_maximum(tmp_path, capsys):
    # INT EN16798 on 1 and 2 July in Seville: the comfort temperature is 25.3 to 25.5 °C, above the maximum of 25 °C
    building = _add_accis(tmp_path, 'timestep', None, script_type='vrf_mm', comfort_standard=[1], category=[2],
                          comfort_mode=[3], hvac_mode=[2], ventilation_control=[0], cooling_setpoint_maximum=25)
    result, output = _verify(tmp_path, building, capsys)
    assert result.empty and result.attrs['compared'] and result.attrs['not_checked'] == []
    assert output.count('can have, between its setpoints): 0 mismatch(es) in 288 timesteps') == 2
    # Without the line that runs the program of a zone, its windows stay closed
    _without(building, f'RunACCIS_{ZONE}', f'run ApplyLimitsVST_{ZONE}')
    result, _ = _verify(tmp_path, building, capsys)
    assert set(result['check']) == {'Check2_VentilationSetpoint'} and set(result['zone_or_window']) == {ZONE}
    # (but in the first timestep, whose running mean is 0 °C)
    assert len(result) == 287 and (result['value_found'] > 25).all() and (result['value_expected'] < 24.9).all()


@needs_energyplus
def test_the_thermostats_of_a_simulation_with_full_air_conditioning(tmp_path, capsys):
    # With the setpoints rounded to 1 °C, which are the outputs and not what the thermostats get
    building = _add_accis(tmp_path, 'timestep', None, comfort_standard=[1], category=[2], comfort_mode=[3],
                          setpoint_accuracy=1)
    result, output = _verify(tmp_path, building, capsys)
    assert result.empty and result.attrs['compared'] and output.count('Check7_') == 4
    # A cooling setpoint 0.5 °C higher in the thermostat of a zone
    program = building.getobject('EnergyManagementSystem:Program', f'ApplyAST_{ZONE}')
    for field in program.fieldnames[2:4]:
        program[field] = program[field].replace('= ACST', '= ACST+0.5')
    result, _ = _verify(tmp_path, building, capsys, epw=str(EPW))
    assert result['check'].value_counts().to_dict() == {'Check7_ACST_Sch': 288}
    np.testing.assert_allclose((result['value_found'] - result['value_expected']).astype(float), 0.5, atol=1e-5)
