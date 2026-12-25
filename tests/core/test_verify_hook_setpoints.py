"""Tests for check 4 of :func:`accim.utils.verification.verify_accim_simulation` in the zones whose setpoints a hook of
the backend of the Python API of EnergyPlus sets (since accim 1.2.0; the entry "A4 and A6" of ``TODO.md``, done on
2026-12-10): the setpoints of the hook that the model keeps (:mod:`accim.sim.ems.hook_arguments`), calculated again
with the values that its sensors read in each timestep, taken from the outputs of the simulation: the relative humidity
that the hook reports (``HookRH_<zone>``), the running mean outdoor temperature of the weather file, and the outputs of
the zones and of the People objects.

The module simulates two days of July of the sample model with EnergyPlus 25.1 once for each case of :data:`CASES`,
each simulation in its own process.
"""
import os
import shutil
import warnings

import numpy as np
import pandas as pd
import pytest

from accim.sim import comfort_hooks as ch
from accim.sim.ems import hook_setpoints as hs

from ._optional import pythermalcomfort_models
from .test_comfort_hooks import EPW, SAMPLE_IDF, ZONES, needs_energyplus

#: The models: name -> (the function that prepares it, its arguments, the options of :func:`_model`)
CASES = {
    # The numbers of the hook, with the outputs at hourly frequency too
    'athb': ('apply_athb_setpoints', {}, dict(frequencies=('timestep', 'hourly'))),
    # The metabolic rate and the air speed of the People objects, and a range that the cooling setpoint reaches
    'athb_people': ('apply_athb_setpoints', dict(met=None, air_speed=None, clo=0.6, temperature_range=(10.0, 27.0)),
                    {}),
    # With a minimum and a maximum of the setpoints of the zones, which bound those of the hook in some timesteps
    'set_table': ('apply_set_setpoints', dict(set_cooling_setpoint=27, set_heating_setpoint=21, met=1.1, clo=0.5,
                                              air_speed=0.1),
                  dict(heating_setpoint_minimum=21.8, cooling_setpoint_maximum=27.2)),
    # The occupants of the People objects, and the mean radiant temperature of the zones
    'set_zone': ('apply_set_setpoints', dict(set_cooling_setpoint=27, set_heating_setpoint=21, method='bisection',
                                             tr_mode='zone'), {}),
    'sun2026': ('apply_sun2026_setpoints', {}, {}),
    # With the fallback of the EMS, which does not set the setpoints of the timesteps in which the hook gives them
    'fallback_hook': ('apply_sun2026_setpoints', dict(ems_fallback=True), {}),
    # That of the setpoints of the SET of apply_set_setpoints (since 2026-12-10), with its hook
    'set_fallback_hook': ('apply_set_setpoints', dict(set_cooling_setpoint=27, set_heating_setpoint=21,
                                                      method='bisection', tr_mode='zone', ems_fallback=True), {}),
    'pmv': ('apply_pmv_hook_setpoints', {}, {}),
    # Comfort standard 24 with no activity of the occupants at night, in which its hook gives no setpoints and
    # calculates no SET (the review of 2026-12-23: the inputs of the SET that the model reports in those timesteps)
    'sun2026_nights': ('apply_sun2026_setpoints', {}, dict(night_without_activity=True)),
    # The first model without the global variable and the outputs of the relative humidity that the hook reads, as
    # the models prepared before accim reported it
    'athb_old': ('apply_athb_setpoints', {}, dict(frequencies=('timestep', 'hourly'), humidity_output=False)),
    # Simulated without their hooks: a model prepared for one, and those with the fallback of the EMS (of comfort
    # standard 24 and of the setpoints of the SET)
    'no_hook': ('apply_athb_setpoints', {}, {}),
    'fallback': ('apply_sun2026_setpoints', dict(ems_fallback=True), {}),
    'set_fallback': ('apply_set_setpoints', dict(set_cooling_setpoint=27, set_heating_setpoint=21, method='bisection',
                                                 tr_mode='zone', ems_fallback=True), {}),
}
WITHOUT_HOOK = ('no_hook', 'fallback', 'set_fallback')
#: The checks of the inputs of the SET that the hooks of the SET report (accim.sim.comfort_hooks.SET_INPUT_OUTPUTS),
#: named after their EMS variables
SET_INPUT_CHECKS = ['Check4_SETin_Clo', 'Check4_SETin_MAT', 'Check4_SETin_MRT', 'Check4_SETin_Met',
                    'Check4_SETin_Posture', 'Check4_SETin_RH', 'Check4_SETin_Vel']
#: The outputs of each hook that check 4 compares, besides the setpoints of the zones
HOOK_CHECKS = {
    'athb': ['Check4_ATHB_PMV', 'Check4_ATHB_clo', 'Check4_ATHB_met', 'Check4_ATHB_saturated'],
    'athb_people': ['Check4_ATHB_PMV', 'Check4_ATHB_clo', 'Check4_ATHB_met', 'Check4_ATHB_saturated'],
    # The SET of the zones (with the table too, since 2026-12-23), the setpoints of the SET, whose checks are named
    # after their EMS variables, and the inputs of the SET as the hook used them (both since that day)
    'set_table': ['Check4_SET', 'Check4_SET_C_SP', 'Check4_SET_H_SP', 'Check4_SETsaturated'] + SET_INPUT_CHECKS,
    'set_zone': ['Check4_SET', 'Check4_SET_C_SP', 'Check4_SET_H_SP', 'Check4_SETsaturated'] + SET_INPUT_CHECKS,
    'sun2026': ['Check4_HoursInCausalBand', 'Check4_SET', 'Check4_SET_C_SP', 'Check4_SET_H_SP', 'Check4_SETsaturated',
                'Check4_TSV_causal'] + SET_INPUT_CHECKS,
    'fallback_hook': ['Check4_HoursInCausalBand', 'Check4_SET', 'Check4_SET_C_SP', 'Check4_SET_H_SP',
                      'Check4_SETsaturated', 'Check4_TSV_causal'] + SET_INPUT_CHECKS,
    'set_fallback_hook': ['Check4_SET', 'Check4_SET_C_SP', 'Check4_SET_H_SP', 'Check4_SETsaturated'] + SET_INPUT_CHECKS,
    'pmv': ['Check4_HookPMV', 'Check4_HookPMVsaturated'],
}
SETPOINT_CHECKS = ['Check4_ACST', 'Check4_ACSTnoTol', 'Check4_AHST', 'Check4_AHSTnoTol', 'Check4_ComfTemp']
STEPS = 2 * 24 * 6


def _without_humidity_output(idf):
    """Remove from a model prepared for a hook the global variable ``HookRH_<zone>`` of each zone and its outputs."""
    def is_humidity(name):
        return str(name).upper().startswith(hs.HUMIDITY_PREFIX.upper())

    for declaration in idf.idfobjects['EnergyManagementSystem:GlobalVariable']:
        declaration.obj[1:] = [name for name in declaration.obj[1:] if not is_humidity(name)]
    for kind, field in (('EnergyManagementSystem:OutputVariable', 'Name'), ('Output:Variable', 'Variable_Name')):
        for output in [output for output in idf.idfobjects[kind] if is_humidity(output[field])]:
            idf.removeidfobject(output)


def _model(folder, name, apply, arguments, frequencies=('timestep',), humidity_output=True,
           night_without_activity=False, **accis):
    """The sample model with the ACCIS (full air-conditioning) for 15 and 16 July, with the outputs at the frequencies
    given, prepared for the setpoints of a hook, with the outputs of the inputs of the occupants; saved as
    ``<name>.idf``. With ``night_without_activity``, the activity level of its People objects is 0 from 20 to 7 h. The
    other arguments are those of :func:`accim.sim.accis.modify_accis`."""
    from accim.sim.accis import add_accis_to_idf, load_idf, modify_accis

    work = folder / 'work'
    work.mkdir(exist_ok=True)
    shutil.copy(SAMPLE_IDF, work / 'model.idf')
    idf = load_idf(work / 'model.idf')
    run_period = idf.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 7, 15
    run_period.End_Month, run_period.End_Day_of_Month = 7, 16
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(idf, script_type='vrf_ac', supply_air_temp_input_method='temperature difference',
                         output_type='standard', output_frequencies=list(frequencies), keep_existing_outputs=False,
                         setpoint_type='temperature', verbose=False)
        if accis:
            modify_accis(idf, **accis)
        if night_without_activity:
            idf.newidfobject('Schedule:Compact', Name='Activity by day', Schedule_Type_Limits_Name='',
                             Field_1='Through: 12/31', Field_2='For: AllDays', Field_3='Until: 07:00', Field_4='0',
                             Field_5='Until: 20:00', Field_6='115', Field_7='Until: 24:00', Field_8='0')
            for people in idf.idfobjects['People']:
                people.Activity_Level_Schedule_Name = 'Activity by day'
        getattr(ch, apply)(idf, **arguments)
        ch.add_people_input_outputs(idf, list(frequencies))
    if not humidity_output:
        _without_humidity_output(idf)
    idf.saveas(str(folder / f'{name}.idf'))


@pytest.fixture(scope='module')
def simulations(tmp_path_factory):
    """The folder with the models of :data:`CASES` and the results of their simulations (``<name>.eso``), each one
    with the hook that it keeps, but those of :data:`WITHOUT_HOOK`."""
    from accim.sim.energyplus_api import run_simulations

    pythermalcomfort_models()
    folder = tmp_path_factory.mktemp('hook_check_4')
    jobs = []
    for name, (apply, arguments, options) in CASES.items():
        _model(folder, name, apply, arguments, **options)
        jobs.append((folder / f'{name}.idf', EPW, {'output_directory': folder, 'output_prefix': name,
                                                   'kept_hook': name not in WITHOUT_HOOK}))
    with warnings.catch_warnings():
        # That of the model simulated without its hook
        warnings.simplefilter('ignore', hs.MissingHookWarning)
        results = run_simulations(jobs, processes=min(len(jobs), os.cpu_count() or 1))
    for result in results:
        assert result.success, result.error
    return folder


def _verify(folder, name, capsys):
    """The mismatches of a simulation, and the lines of check 4 of its summary."""
    from accim.utils.verification import verify_accim_simulation

    capsys.readouterr()
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        result = verify_accim_simulation(str(folder / f'{name}.eso'), str(folder / f'{name}.idf'), epw=str(EPW))
    printed = capsys.readouterr().out
    lines = printed.split('--- Check 4')[1].split('\n---')[0].splitlines()[1:]
    return result, [line for line in lines if line.startswith('  ')]


def _checked(lines, zone):
    """The timesteps that each check of a zone compared, by its name: ``{check: (mismatches, timesteps)}``."""
    found = {}
    for line in lines:
        if line.startswith(f"  '{zone}' Check4_") and 'mismatch(es) in' in line:
            check = line.split()[1]
            counts = line.rsplit(': ', 1)[1].split()
            found[check] = (int(counts[0]), int(counts[3]))
    return found


def _outputs(folder, name):
    """The outputs of a simulation, and its model."""
    from accim.sim.accis import load_idf
    from accim.utils.outputs import read_eso_using_readvarseso

    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        eso = read_eso_using_readvarseso(eso_file_path=str(folder / f'{name}.eso'), only_run_period=True,
                                         cleanup=False)
    return load_idf(folder / f'{name}.idf'), eso['data']


def _column(frame, start):
    [found] = [column for column in frame.columns if ':'.join(map(str, column[:2])).upper() == start.upper()]
    return frame[found].to_numpy(dtype=float)


@needs_energyplus
@pytest.mark.parametrize('name', list(HOOK_CHECKS))
def test_check_4_calculates_the_setpoints_of_the_hook_again(simulations, capsys, name):
    result, lines = _verify(simulations, name, capsys)

    # No mismatch: the setpoints of the zones and the outputs of the hook are those of the hook that the model keeps,
    # to the tolerance of the calculations of the EMS (0.001 K)
    assert result.empty, result.to_string()
    for zone in ZONES:
        [note] = [line for line in lines if line.startswith(f"  '{zone}': the setpoints of the hook")]
        assert f'the relative humidity of HookRH_{zone}' in note
        assert note.endswith(f'given in {STEPS} of {STEPS} timesteps.')
        checked = _checked(lines, zone)
        assert sorted(checked) == sorted(SETPOINT_CHECKS + HOOK_CHECKS[name])
        for check, (mismatches, timesteps) in checked.items():
            # The outputs that depend on the mean air temperature are not checked in the first timestep, whose sensor
            # read that of the timestep before the run period: among the inputs of the SET that its hooks report, the
            # temperatures of the zone and the air speed (which depends on the SET with air_speed_heating)
            first = check in ('Check4_ATHB_PMV', 'Check4_SET', 'Check4_HookPMV', 'Check4_TSV_causal',
                              'Check4_HoursInCausalBand', 'Check4_SETin_MAT', 'Check4_SETin_MRT', 'Check4_SETin_Vel')
            assert (mismatches, timesteps) == (0, STEPS - 1 if first else STEPS), check
    assert not any('not checked' in line for line in lines)


@needs_energyplus
def test_the_simulations_of_check_4_have_what_they_are_for(simulations):
    # The cases are not trivial: the relative humidity that the hooks read is not that of the output of the zone, the
    # cooling setpoint of a model reaches its range, the minimum and the maximum bound the setpoints of another in
    # some timesteps, and the hooks ran or not
    _, data = _outputs(simulations, 'athb_people')
    frame = data['Timestep']
    read = _column(frame, 'EMS:HookRH_Block1_Zone1')
    reported = _column(frame, 'BLOCK1:ZONE1:Zone Air Relative Humidity')
    assert read.min() > 20 and np.abs(read[1:] - reported[:-1]).max() > 1
    saturated = _column(frame, 'EMS:ATHB_saturated_Block1_Zone1')
    assert 0 < (saturated > 0).sum() < STEPS
    _, data = _outputs(simulations, 'set_table')
    frame = data['Timestep']
    cooling = _column(frame, 'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_Block1_Zone1')
    heating = _column(frame, 'EMS:Adaptive Heating Setpoint Temperature_No Tolerance_Block1_Zone1')
    assert cooling.max() == pytest.approx(27.2) and 0 < np.isclose(cooling, 27.2).sum() < STEPS
    assert heating.min() == pytest.approx(21.8) and 0 < np.isclose(heating, 21.8).sum() < STEPS
    for name in WITHOUT_HOOK:
        _, data = _outputs(simulations, name)
        assert not _column(data['Timestep'], 'EMS:HookRH_Block1_Zone1').any()


@needs_energyplus
@pytest.mark.parametrize('name', ['sun2026', 'fallback_hook', 'set_table', 'set_zone', 'set_fallback_hook'])
def test_the_eso_file_has_the_data_of_the_set_of_each_zone(simulations, name):
    # The entry of TODO.md of 2026-12-23 (the data of the causal comfort zone in the ESO file): with the hook, the ESO
    # file of a model of the setpoints of the SET (comfort standard 24 among them) has, for each zone, every input of
    # the SET as the hook used it, the SET and its two setpoints, without another function; and the SET of those
    # inputs alone is SET_<zone> in every timestep of the run period, the first one too
    building, data = _outputs(simulations, name)
    frame = data['Timestep']
    assert len(frame) == STEPS
    hook = ch.hook_from_model(building)
    posture = {1.0: 'sitting', 2.0: 'standing'}
    for zone in ZONES:
        names = ch.set_input_outputs(zone)
        assert names == [f'SET Input {name}_{zone}' for name in (
            'Air Temperature', 'Mean Radiant Temperature', 'Air Speed', 'Relative Humidity', 'Metabolic Rate',
            'Clothing Insulation', 'Posture')]
        inputs = [_column(frame, f'EMS:{output}') for output in names]
        # The relative humidity of those inputs is that which the hook read in each timestep (these hooks calculate
        # the SET of their zones in every timestep)
        np.testing.assert_array_equal(inputs[3], _column(frame, f'EMS:HookRH_{zone}'))
        reported = _column(frame, f'EMS:SET_{zone}')
        again = [ch.standard_effective_temperature(*(float(values[row]) for values in inputs[:-1]),
                                                   posture[float(inputs[-1][row])]) for row in range(STEPS)]
        np.testing.assert_allclose(reported, again, rtol=0, atol=1e-9)
        assert 15 < reported.min() < reported.max() < 40
        # The inputs: the temperatures of the zone and its humidity change, and the occupants are those of the hook
        # (its numbers, with the table) or those of the People objects of the sample model (1.06 met, sitting)
        air, radiant, speed, humidity, met, clo, sitting = inputs
        assert np.ptp(air) > 1 and np.ptp(radiant) > 1 and np.ptp(humidity) > 5 and set(sitting) == {1.0}
        if name == 'set_table':
            assert (set(speed), set(met), set(clo)) == ({0.1}, {1.1}, {0.5})
        else:
            assert 1.0 < met.min() <= met.max() < 1.1 and 0.1 < speed.min() <= speed.max() < 0.2
        # The setpoints of the SET on their own scale: the two numbers of the hook in every timestep
        for output, value in zip(ch.SET_SETPOINT_OUTPUTS, (hook.set_heating_setpoint, hook.set_cooling_setpoint)):
            np.testing.assert_allclose(_column(frame, f'EMS:{output}_{zone}'), value, rtol=0, atol=1e-9)
    # A model of the hook of the PMV has none of them, but the relative humidity that its hook read
    _, data = _outputs(simulations, 'pmv')
    names = [str(column[1]) for column in data['Timestep'].columns if str(column[0]).upper() == 'EMS']
    assert sorted(name for name in names if name.startswith('Hook') and 'PMV' not in name) == [
        f'HookRH_{zone}' for zone in ZONES]
    assert not [name for name in names if name.startswith('SET')]


@needs_energyplus
def test_the_inputs_of_the_set_in_the_timesteps_without_it(simulations, capsys):
    # The review of 2026-12-23: with no activity of the occupants from 20 to 7 h, the hook of comfort standard 24 gives
    # no setpoints and calculates no SET in those timesteps, in which SET_<zone> keeps its value (finding A5 of the
    # self-audit of 2026-11-11). Its seven inputs keep theirs with it, the relative humidity too, so that the SET of
    # the reported inputs is the reported SET in every timestep; the relative humidity that the hook read in each
    # timestep is another output, HookRH_<zone>, which goes on changing
    building, data = _outputs(simulations, 'sun2026_nights')
    frame = data['Timestep']
    posture = {1.0: 'sitting', 2.0: 'standing'}
    for zone in ZONES:
        key = zone.replace('_', ':').upper()
        inputs = [_column(frame, f'EMS:{output}') for output in ch.set_input_outputs(zone)]
        reported = _column(frame, f'EMS:SET_{zone}')
        read = _column(frame, f'EMS:HookRH_{zone}')
        [activity] = [frame[column].to_numpy(dtype=float) for column in frame.columns
                      if str(column[0]).upper() == 'ACTIVITY BY DAY' and str(column[1]).upper() == 'SCHEDULE VALUE']
        without = activity == 0
        assert without.sum() == 2 * 11 * 6 and without[0]
        # The SET of the reported inputs alone is the reported SET in every timestep, by day and by night: the run
        # period begins at night, with the SET and the inputs of the last timestep with occupants of its warm-up days
        again = [ch.standard_effective_temperature(*(float(values[row]) for values in inputs[:-1]),
                                                   posture[float(inputs[-1][row])]) for row in range(STEPS)]
        np.testing.assert_allclose(reported, again, rtol=0, atol=1e-9)
        # By night, the SET and its seven inputs are those of the last timestep with a SET, while the relative
        # humidity that the hook read changes; by day, the relative humidity of the inputs is the one that it read
        kept = np.flatnonzero(without)[1:]
        assert (reported[kept] == reported[kept - 1]).all()
        for values in inputs:
            assert (values[kept] == values[kept - 1]).all()
        assert (read[kept] != read[kept - 1]).mean() > 0.9 and (read > 0).all()
        day = np.flatnonzero(~without)
        np.testing.assert_array_equal(inputs[3][day], read[day])
        assert (reported[day][1:] != reported[day][:-1]).mean() > 0.9
        assert (inputs[4] > 1.0).all() and set(inputs[6]) == {1.0}
        # The setpoints of the SET are those of the hook in every timestep, by night too
        hook = ch.hook_from_model(building)
        for output, value in zip(ch.SET_SETPOINT_OUTPUTS, (hook.set_heating_setpoint, hook.set_cooling_setpoint)):
            np.testing.assert_allclose(_column(frame, f'EMS:{output}_{zone}'), value, rtol=0, atol=1e-9)
        # And the hours within the causal band are those of the timesteps with occupants
        hours = _column(frame, f'EMS:HoursInCausalBand_{zone}')
        assert not hours[without].any() and hours[~without].any(), key
    # Check 4 calculates the hook again without a mismatch, in the timesteps in which it calculated the SET
    result, lines = _verify(simulations, 'sun2026_nights', capsys)
    assert result.empty, result.to_string()
    for zone in ZONES:
        checked = _checked(lines, zone)
        assert set(SET_INPUT_CHECKS) | {'Check4_SET', 'Check4_SET_H_SP', 'Check4_SET_C_SP'} <= set(checked)
        assert all(mismatches == 0 for mismatches, _ in checked.values())
        assert 0 < checked['Check4_SETin_RH'][1] < STEPS and checked['Check4_SET_H_SP'][1] == STEPS


@needs_energyplus
def test_the_output_of_the_relative_humidity_changes_no_other_result(simulations, capsys):
    # A model prepared before accim reported the relative humidity that the hook reads (the same model, without the
    # global variable HookRH_<zone> and its outputs) runs with the same hook, and its results are those of the model
    # with them, digit by digit
    _, new = _outputs(simulations, 'athb')
    building, old = _outputs(simulations, 'athb_old')
    assert hs.HUMIDITY_PREFIX.upper() not in (simulations / 'athb_old.idf').read_text(encoding='latin-1').upper()
    for frequency in ('Timestep', 'Hourly'):
        added = [column for column in new[frequency].columns
                 if str(column[1]).upper().startswith(hs.HUMIDITY_PREFIX.upper())]
        assert len(added) == len(ZONES) and len(old[frequency]) == (STEPS if frequency == 'Timestep' else 48)
        same = new[frequency].drop(columns=added)
        assert sorted(same.columns) == sorted(old[frequency].columns)
        pd.testing.assert_frame_equal(same, old[frequency][list(same.columns)], check_exact=True)
    # Its zones are not checked, and the summary says why
    result, lines = _verify(simulations, 'athb_old', capsys)
    assert result.empty
    for zone in ZONES:
        assert (f"  '{zone}': not checked (its setpoints are those of a hook of the API backend, "
                f"ApplyHookSetpoints_{zone}: without the output HookRH_{zone} at timestep frequency, the relative "
                f"humidity that the hook read, which the models prepared with accim 1.2.0 or later report).") in lines


@needs_energyplus
def test_check_4_tells_what_it_cannot_check_of_a_hook(simulations, monkeypatch):
    from accim.sim.ems.hook_arguments import PROGRAM
    from accim.utils.verification import _setpoint_mismatches

    building, data = _outputs(simulations, 'athb_people')
    frame = data['Timestep']

    def lines_of(frame, model=building):
        rows, lines = _setpoint_mismatches(model, {'Timestep': frame}, str(EPW), 1e-3)
        return rows, [line for line in lines if 'not checked' in line or line.endswith('.')]

    def without(*fragments):
        return frame[[column for column in frame.columns
                      if not any(fragment.upper() in ':'.join(map(str, column[:2])).upper() for fragment in fragments)]]

    # The outputs at hourly frequency only
    hourly_building, hourly = _outputs(simulations, 'athb')
    rows, lines = _setpoint_mismatches(hourly_building, {'Hourly': hourly['Hourly']}, str(EPW), 1e-3)
    assert rows == [] and sorted(line for line in lines if 'not checked' in line) == [
        f"  '{zone}': not checked (its setpoints are those of a hook of the API backend, ApplyHookSetpoints_{zone}: "
        f"they are checked with the outputs at timestep frequency)." for zone in ZONES]
    # Without the relative humidity that the hook read (a model prepared before accim reported it)
    rows, lines = lines_of(without('HookRH_'))
    assert rows == [] and all('not checked' in line and 'without the output HookRH_' in line for line in lines)
    assert len(lines) == 2
    # Without an output that a sensor of the hook reads: the schedules of the People objects
    rows, lines = lines_of(without('Schedule Value'))
    assert rows == [] and len(lines) == 2
    for line in lines:
        assert "not checked" in line and "without the output(s) 'Schedule Value' of " in line
        assert 'add_people_input_outputs requests those of the zones and of the People objects' in line
    # Without the temperatures of the zone, on which the setpoints of the ATHB do not depend: the setpoints and the
    # outputs that do not depend on them are checked, the ATHB_PMV is not
    rows, lines = _setpoint_mismatches(building, {'Timestep': without('Zone Mean Air Temperature')}, str(EPW), 1e-3)
    assert rows == []
    for zone in ZONES:
        [note] = [line for line in lines if line.startswith(f"  '{zone}': the setpoints of the hook")]
        assert ('its outputs that depend on the temperatures of the zone are not checked, without the output(s) '
                "'Zone Mean Air Temperature' of ") in note
        assert note.endswith(' at timestep frequency (add_people_input_outputs requests them).')
        checked = _checked(lines, zone)
        assert checked['Check4_ATHB_PMV'] == (0, 0) and checked['Check4_ATHB_clo'] == (0, STEPS)
        assert checked['Check4_ACST'] == (0, STEPS)
    # A model that does not keep the arguments of its hook (those prepared before accim 1.2.0)
    stripped, _ = _outputs(simulations, 'athb_people')
    stripped.removeidfobject(stripped.getobject('EnergyManagementSystem:Program', PROGRAM))
    rows, lines = lines_of(frame, stripped)
    assert rows == [] and len(lines) == 2
    assert all('the model does not keep the arguments of its hook' in line for line in lines)
    # A hook that cannot be made, as without pythermalcomfort
    def no_hook(model):
        raise ImportError('pythermalcomfort is not installed')

    monkeypatch.setattr(ch, 'hook_from_model', no_hook)
    rows, lines = lines_of(frame)
    assert rows == [] and sorted(lines) == [
        f"  '{zone}': not checked (its setpoints are those of a hook of the API backend, ApplyHookSetpoints_{zone}: "
        f"pythermalcomfort is not installed)." for zone in ZONES]


@needs_energyplus
def test_check_4_finds_the_setpoints_that_are_not_those_of_the_hook(simulations):
    from accim.utils.verification import _setpoint_mismatches

    # The outputs of a simulation against a model whose hook has another cooling setpoint of the ATHB_PMV: the cooling
    # setpoints of the zones are not those of its hook; the heating ones, the clothing and the metabolic rate are
    building, data = _outputs(simulations, 'athb')
    ch.modify_athb_setpoints(building, athb_cooling_setpoint=0.3)
    rows, _ = _setpoint_mismatches(building, {'Timestep': data['Timestep']}, str(EPW), 1e-3)
    assert {row['check'] for row in rows} == {'Check4_ACST', 'Check4_ACSTnoTol'}
    assert {row['zone_or_window'] for row in rows} == set(ZONES) and len(rows) == 2 * 2 * STEPS
    # The relative humidity of another timestep: the setpoints are not those of the hook with it
    building, data = _outputs(simulations, 'set_zone')
    frame = data['Timestep'].copy()
    [humidity] = [column for column in frame.columns if str(column[1]).upper() == 'HOOKRH_BLOCK1_ZONE1']
    frame[humidity] = np.roll(frame[humidity].to_numpy(), 1)
    rows, _ = _setpoint_mismatches(building, {'Timestep': frame}, str(EPW), 1e-3)
    assert rows and {row['zone_or_window'] for row in rows} == {'Block1_Zone1'}
    assert {row['check'] for row in rows} >= {'Check4_ACST', 'Check4_AHST', 'Check4_SET'}
    # The outputs of the setpoints of the SET (since 2026-12-23) against a model whose hook has another cooling
    # setpoint of the SET: that output of each zone is not that of its hook in any timestep, and that of the heating
    # setpoint of the SET and the SET of the zones, which do not depend on it, are
    building, data = _outputs(simulations, 'set_table')
    ch.modify_set_setpoints(building, set_cooling_setpoint=27.5)
    rows, _ = _setpoint_mismatches(building, {'Timestep': data['Timestep']}, str(EPW), 1e-3)
    checks = {row['check'] for row in rows}
    assert 'Check4_SET_C_SP' in checks and not checks & {'Check4_SET_H_SP', 'Check4_SET', 'Check4_AHST'}
    wrong = [row for row in rows if row['check'] == 'Check4_SET_C_SP']
    assert len(wrong) == len(ZONES) * STEPS and {row['zone_or_window'] for row in wrong} == set(ZONES)
    assert {(row['value_found'], row['value_expected']) for row in wrong} == {(27.0, 27.5)}
    assert all('SET Cooling Setpoint_' in row['description'] for row in wrong)


@needs_energyplus
def test_check_4_of_the_simulations_without_the_hook(simulations, capsys):
    # A model prepared for a hook and simulated without it: a mismatch in each zone, and the setpoints of the zones
    # are those of their comfort standard
    result, lines = _verify(simulations, 'no_hook', capsys)
    assert list(result['check']) == ['Check4_hook'] * 2 and sorted(result['zone_or_window']) == ZONES
    assert all('no hook ran in the simulation of a zone prepared for the setpoints of a hook' in description
               for description in result['description'])
    for zone in ZONES:
        assert any(line.startswith(f"  '{zone}' Check4_hook: no hook ran in the simulation") for line in lines)
        checked = _checked(lines, zone)
        assert sorted(checked) == sorted(SETPOINT_CHECKS)
        assert all(counts == (0, STEPS) for counts in checked.values())
    # With the fallback of the EMS (of comfort standard 24, and of the setpoints of the SET of apply_set_setpoints),
    # the setpoints are those of the fallback: not checked
    for name in ('fallback', 'set_fallback'):
        result, lines = _verify(simulations, name, capsys)
        assert result.empty
        for zone in ZONES:
            assert (f"  '{zone}': not checked (no hook ran in the simulation, in which the output of the relative "
                    f"humidity that it reads is 0: the setpoints are those of the fallback of the EMS, "
                    f"SetSETFeedback_{zone}).") in lines
            assert not _checked(lines, zone)
