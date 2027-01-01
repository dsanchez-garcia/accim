"""The checks of ``verify_accim_simulation`` against the EMS programs of a model, without EnergyPlus: the Erl
interpreter of accim runs the whole EMS with the outputs of the tests (``_accis_run.py``), and the checks calculate
again what its programs report. They have to agree, and to find what is changed in the outputs."""
import numpy as np
import pytest

from ._accis_run import AccisRun
from ._eppy_idd import accis_model

ONE, TWO = 'Block1_Zone1', 'Block1_Zone2'
ZONE_1, ZONE_2 = 'Block1:Zone1', 'Block1:Zone2'
TOLERANCE = 1e-3


def _model(script_type='vrf_ac', one=None, two=None, long_term=False, **arguments):
    from accim.sim.accis import modify_accis
    from accim.sim.ems.long_term_discomfort import set_long_term_discomfort_code

    idf = accis_model(script_type, lambda model: [setattr(timestep, 'Number_of_Timesteps_per_Hour', 2)
                                                  for timestep in model.idfobjects['Timestep']])
    zones = {zone: own for zone, own in ((ONE, one), (TWO, two)) if own}
    modify_accis(idf, **{**dict(comfort_standard=1, category=2, comfort_mode=3), **arguments},
                 zone_arguments=zones or None)
    if long_term:
        set_long_term_discomfort_code(idf, ['timestep'])
    return idf


def _days(run, days, **outputs):
    """Days with a wave of temperature, occupied from 8 to 18 h, that go above and below the setpoints."""
    return run.steps(days, **{**dict(
        operative=lambda day, hour: 24 + 6 * np.sin(2 * np.pi * (hour + 5 * day) / 24),
        outdoor=lambda day, hour: 20 + 5 * np.sin(2 * np.pi * (hour - 8) / 24),
        rmot=lambda day, hour: 14 + day % 7, pmot=lambda day, hour: 14 + day % 5,
        occupants=lambda day, hour: 2 * (8 < hour <= 18)), **outputs})


def _check(name, idf, frame, tolerance=TOLERANCE):
    """The mismatches of a check, by the zone and the check of each one, and the timesteps that it compared."""
    import re

    from accim.utils import verification

    mismatches, lines = getattr(verification, f'_{name}_mismatches')(idf, {'Timestep': frame}, tolerance)
    compared = sum(int(number) for line in lines for number in re.findall(r'mismatch\(es\) in (\d+) timesteps', line))
    found = {}
    for row in mismatches:
        found.setdefault((row['zone_or_window'], row['check']), []).append(
            (row['timestep'], row['value_found'], row['value_expected']))
    return found, compared


def _column(frame, key, variable):
    return next(column for column in frame.columns if (column[0], column[1]) == (key, variable))


# ----------------------------------------------------------------------------------------------------------
# The hours and the setpoints of the thermostats
# ----------------------------------------------------------------------------------------------------------

def test_the_hours_are_those_of_the_programs():
    idf = _model(long_term=True, two=dict(comfort_standard=2, category=80, comfort_mode=2))
    run = _days(AccisRun(idf, timesteps=2), [180, 181])
    run.begin()                                                     # another environment: the dates go back
    frame = _days(run, [20, 21]).outputs()
    for name in ('hour_counter', 'long_term'):
        found, compared = _check(name, idf, frame)
        assert found == {} and compared >= 2 * 2 * 94, name
    # 1 K above its limit for half an hour, 0.5 Kh, and not 1: the check says what it expects
    zone, variable = ONE, 'Degree Hours Above Upper Limit'
    hot = np.flatnonzero(frame[_column(frame, 'EMS', f'{variable}_{zone}')] > 0)[0]
    changed = frame.copy()
    changed.iloc[hot, frame.columns.get_loc(_column(frame, 'EMS', f'{variable}_{zone}'))] *= 2
    found, _ = _check('long_term', idf, changed)
    (label, value, expected), = found[zone, f'Check6_{variable}']
    assert label == frame.index[hot] and value == pytest.approx(2 * expected, rel=1e-4)


def test_a_zone_between_two_crossed_setpoints_is_too_hot_and_not_too_cold():
    """As the programs count it, with natural ventilation: its heating minimum is above its cooling setpoint."""
    idf = _model('vrf_mm', hvac_mode=1, one=dict(heating_setpoint_minimum=27))
    frame = _days(AccisRun(idf, timesteps=2), [180], rmot=10).outputs()
    assert _check('hour_counter', idf, frame)[0] == {}
    hours = [frame[_column(frame, 'EMS', f'Discomfortable Applicable {side} Hours_{ONE}')].sum()
             for side in ('Hot', 'Cold')]
    assert min(hours) > 0 and sum(hours) == pytest.approx(24)


@pytest.mark.parametrize('mode', [0, 1, 2])
def test_the_setpoints_of_the_thermostats_are_those_of_the_programs(mode):
    """On a design day of the run period without occupants too."""
    idf = _model('vrf_mm', hvac_mode=mode, ventilation_control=0, mixed_mode_control='default')
    frame = _days(_days(AccisRun(idf, timesteps=2), [180]), [181], occupants=0, design_day=1).outputs()
    found, compared = _check('thermostat', idf, frame)
    assert found == {} and compared > 2 * 2 * 48
    # Half a kelvin more in an occupied timestep and on the design day
    column = frame.columns.get_loc(_column(frame, f'ACST_Sch_{ONE}', 'Schedule Value'))
    for row in (19, 60):
        frame.iloc[row, column] += 0.5
    found, _ = _check('thermostat', idf, frame)
    assert [label for label, *_ in found[ONE, 'Check7_ACST_Sch']] == [frame.index[row] for row in (19, 60)]


# ----------------------------------------------------------------------------------------------------------
# The limiter of the drift and what the windows follow
# ----------------------------------------------------------------------------------------------------------

def test_the_setpoints_of_the_limiter_of_the_drift_are_those_of_the_programs():
    idf = _model(one=dict(drift_mode='rate', max_drift_rate=0.3, heating_setpoint_minimum=21.2,
                          cooling_setpoint_maximum=27.2),
                 two=dict(drift_mode='window', delta_cool=1, delta_heat=2.5, alpha_indoor=0.7, initial_T_rm_in=24))
    run = _days(AccisRun(idf, timesteps=2), range(180, 186))
    run.begin()
    frame = _days(run, range(20, 23)).outputs()
    found, compared = _check('drift', idf, frame)
    assert found == {} and compared > 2 * 9 * 47
    for zone, output in ((ONE, 'Adaptive Cooling Setpoint Temperature_No Tolerance'), (TWO, 'T_rm_in')):
        changed = frame.copy()
        changed.iloc[100, frame.columns.get_loc(_column(frame, 'EMS', f'{output}_{zone}'))] += 0.2
        assert frame.index[100] in [label for (own, _), rows in _check('drift', idf, changed)[0].items()
                                    if own == zone for label, *_ in rows]


def test_what_the_windows_follow_is_what_the_programs_give_them():
    idf = _model('vrf_mm', hvac_mode=2, ventilation_control=0, mixed_mode_control='default',
                 one=dict(min_outdoor_temp_offset=4, ventilation_setpoint_offset=0.5),
                 two=dict(min_outdoor_temp_offset=6, ventilation_control=1))
    frame = _days(AccisRun(idf, timesteps=2), [180, 181]).outputs()
    found, compared = _check('ventilation_setpoint', idf, frame)
    assert found == {} and compared == 2 * 2 * 96
    for output in ('Minimum Outdoor Temperature for ventilation', 'Ventilation Setpoint Temperature'):
        changed = frame.copy()
        changed[_column(frame, 'EMS', f'{output}_{ONE}')] += 0.5
        (_, rows), = _check('ventilation_setpoint', idf, changed)[0].items()
        assert len(rows) == 96 and all(value - expected == pytest.approx(0.5) for _, value, expected in rows)
