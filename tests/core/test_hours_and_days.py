"""The conditions of the EMS programs of accim on the hour and on the day (``CurrentTime``, ``Hour``, ``Minute`` and
``DayOfYear``). The programs run at the calling point BeginTimestepBeforePredictor, where the clock of the EMS is the
end of the timestep, in standard time: ``CurrentTime`` is 24, and not 0, in the last one of a day. Until 2026-12-31, the
ventilation setpoint of ESP CTE had no value in that timestep, so the zone took that of the zone that ran before it."""
import itertools
import re
import subprocess
from types import SimpleNamespace

import pandas as pd
import pytest

from accim.energyplus import find_energyplus
from accim.sim.ems import program_lines as pl
from accim.sim.ems import programs as pr
from accim.sim.ems.design_day_mean import FIRST_TIMESTEP
from accim.sim.ems.erl import ErlProgramSet, variables_in_programs
from accim.sim.ems.inputs import input_lines, input_values
from accim.sim.ems.outdoor_metric import building_program_lines
from accim.sim.ems.programs import accis_programs
from accim.sim.ems.setast import COOLING_SEASON_LINES, MODULAR_COMFORT_MODES

from .test_design_day_mean import _modify
from .test_imac_r import EPW, STEPS, ZONES, _output_idf, _programs, _run_energyplus, needs_energyplus, needs_idd

ESP_CTE = dict(comfort_standard=0, category=1, comfort_mode=0)
ASHRAE_55 = dict(comfort_standard=2, category=80, comfort_mode=3)


def _interpreter(programs):
    return ErlProgramSet(programs, global_variables=set().union(*variables_in_programs(programs).values()))


def _hours(timesteps):
    """The ends of the timesteps of a day, in hours, as EnergyPlus calculates them."""
    return [hour + step * (1 / timesteps) for hour in range(24) for step in range(1, timesteps + 1)]


# The ventilation setpoint ----------------------------------------------------------------------------------------

@pytest.mark.parametrize('timesteps', [1, 4, 6, 60])
def test_every_timestep_of_a_day_has_its_ventilation_setpoint(timesteps):
    # SetVST begins without a value: with every comfort standard, comfort mode and ventilation control, and the mean
    # outdoor temperature below, within and above the limits, it gives one, between the setpoints
    lines = pl.with_automatic_opening(pl.set_vst_lines(True), True)
    erl = _interpreter({'SetVST': lines})
    for name, value in dict(roundedACST=26, roundedAHST=20, ComfTemp=23, AHSTall=10, ACSTaul=30, VSToffset=0,
                            MinOToffset=7).items():
        erl.set(name, value)
    metrics = (0, 20, 40)
    modes = [(number, mode) for number, own in MODULAR_COMFORT_MODES.items() for mode in (own if number else [0])]
    # The hours at which a condition changes, and one more
    hours = [hour for hour in _hours(timesteps) if timesteps < 60 or abs(hour - round(hour)) < 0.05]
    for (number, mode), control, metric in itertools.product(modes, range(5), metrics):
        for name, value in dict(ComfStand=number, ComfMod=mode, VentCtrl=control, RMOT=metric, PMOT=metric,
                                Tout_metric=metric).items():
            erl.set(name, value)
        for hour in hours:
            erl.set('CurrentTime', hour)
            erl.set('VST', None)
            erl.run('SetVST')
            found = erl.get('VST')
            assert found is not None and 20 <= found <= 26, (number, mode, control, metric, hour)
            if number == 0 and control in (0, 2, 4):
                assert found == (22.5 if 7 <= hour < 15 else 23), hour


def _mixed_mode(zone_arguments):
    """The programs of the ACCIS of two zones in mixed mode, each one with a window, at the beginning of a day."""
    model = SimpleNamespace(ems_names=['Zone1', 'Zone2'], ems_zones=['Zone1', 'Zone2'], is_mixed_mode=True,
                            script_type='vrf_mm', windows=['Zone1_Win', 'Zone2_Win'], window_zones=['Zone1', 'Zone2'])
    programs = dict(accis_programs(model))
    for zone, arguments in zone_arguments.items():
        arguments = dict(dict(hvac_mode=2, ventilation_control=0, setpoint_tolerance=0.1), **arguments)
        programs[f'SetInputData_{zone}'] = input_lines(input_values(arguments), mixed_mode=True)
    erl = _interpreter(programs)
    for name in set().union(*variables_in_programs(programs).values()):
        erl.set(name, 0)
    erl.run('InitASTvariables')
    for name in ('Zone1_OpT', 'Zone2_OpT', 'RMOT', 'PMOT'):
        erl.set(name, 20)
    return erl


@pytest.mark.parametrize('timesteps', [1, 6])
@pytest.mark.parametrize('zone_arguments', [
    {'Zone1': ASHRAE_55, 'Zone2': ESP_CTE},
    {'Zone1': ESP_CTE, 'Zone2': ASHRAE_55},
    # The same comfort standard, with other ventilation arguments
    {'Zone1': ESP_CTE, 'Zone2': dict(ESP_CTE, ventilation_setpoint_offset=1)},
    {'Zone1': dict(ESP_CTE, ventilation_control=1), 'Zone2': ESP_CTE}])
def test_the_ventilation_setpoint_of_a_zone_is_not_that_of_another_one(zone_arguments, timesteps):
    alone = {zone: _mixed_mode({'Zone1': own, 'Zone2': own}) for zone, own in zone_arguments.items()}
    together = _mixed_mode(zone_arguments)
    for hour in _hours(timesteps):
        for erl in (together, *alone.values()):
            erl.set('CurrentTime', hour)
            for zone in zone_arguments:
                erl.run(f'RunACCIS_{zone}')
        for zone, erl in alone.items():
            for name in ('VST', 'ACST', 'AHST'):
                assert together.get(f'{name}_{zone}') == erl.get(f'{name}_{zone}'), (hour, zone, name)
    # The last timestep of the day of ESP CTE, the middle of its 17 and 27 °C
    [zone] = [zone for zone, own in zone_arguments.items() if own == ESP_CTE]
    assert together.get(f'VST_{zone}') == pytest.approx(22, abs=1e-3)
    assert (together.get(f'ACST_{zone}'), together.get(f'AHST_{zone}')) == (pytest.approx(26.9, abs=1e-3),
                                                                            pytest.approx(17.1, abs=1e-3))


@needs_energyplus
def test_the_last_timestep_of_the_day_of_esp_cte_in_energyplus(tmp_path, monkeypatch):
    # With accim until 2026-12-31 (EnergyPlus 25.1, two days of January in Seville, 6 timesteps per hour), the
    # ventilation setpoint of the zone with ESP CTE at 24:00 was that of the zone with ASHRAE 55: 20.98 and 20.94 °C
    model = _output_idf(tmp_path / 'model', monkeypatch, (1, 10), (1, 11), 'timestep', comfort_standard=[0],
                        category=[1], comfort_mode=[0], zone_arguments={'Block1:Zone2': ASHRAE_55})
    results = _run_energyplus(model, tmp_path / 'out')
    assert len(results) == 2 * 24 * STEPS
    hours = [hour for _ in range(2) for hour in _hours(STEPS)]
    columns = {name: [results[f'EMS:{name}_{zone} [C](TimeStep)'] for zone in ZONES]
               for name in ('Ventilation Setpoint Temperature', 'Adaptive Cooling Setpoint Temperature_No Tolerance',
                            'Adaptive Heating Setpoint Temperature_No Tolerance')}
    ventilation, others = columns['Ventilation Setpoint Temperature']
    assert (others - 22).abs().min() > 0.3
    assert ventilation.tolist() == pytest.approx([22.5 if 7 <= hour < 23 else 22 for hour in hours], abs=1e-3)
    # Its setpoints: in the last timestep of the day, those of the night, which the zone keeps from the timestep before
    cooling, heating = (columns[f'Adaptive {side} Setpoint Temperature_No Tolerance'][0]
                        for side in ('Cooling', 'Heating'))
    assert cooling.tolist() == pytest.approx([25 if 8 <= hour < 23 else 27 for hour in hours], abs=1e-3)
    assert heating.tolist() == pytest.approx([20 if 8 <= hour < 23 else 17 for hour in hours], abs=1e-3)


# The models of earlier versions ------------------------------------------------------------------------------------

def _of_the_development(idf):
    """A model in mixed mode as the development of accim 1.2.0 wrote it until 2026-12-31: SetVST without a branch of
    ESP CTE for the last timestep of the day."""
    program = idf.getobject('EnergyManagementSystem:Program', 'SetVST')
    pr.set_program_lines(program, pl.without_the_last_timestep(pr.get_program_lines(program)))
    return idf


def test_the_ventilation_setpoint_of_the_earlier_versions():
    lines = list(pl.set_vst_lines(True, [9]))
    earlier = pl.without_the_last_timestep(lines)
    [changed] = [n for n, (line, old) in enumerate(zip(lines, earlier)) if line != old]
    assert (lines[changed], earlier[changed]) == ('else', 'elseif (CurrentTime < 24)') and len(lines) == len(earlier)
    assert lines[changed - 2] == 'elseif (CurrentTime < 23)'
    assert earlier in pl.vst_lines_of_earlier_versions(True, [9])
    # Those of accim 1.0 and 1.1, and of the development until 2026-12-29, had that condition too
    for metric in (False, True):
        versions = pl.vst_lines_of_earlier_versions(metric)
        assert len({tuple(own) for own in versions}) == 3 and list(pl.set_vst_lines(metric)) not in versions
        assert all(own.count('elseif (CurrentTime < 24)') == 1 for own in versions)


@needs_idd
def test_a_model_of_an_earlier_version_with_esp_cte(tmp_path, monkeypatch):
    from accim.sim.accis import load_idf

    idf = load_idf(_output_idf(tmp_path / 'model', monkeypatch, (1, 10), (1, 11), 'timestep', comfort_standard=[0],
                               category=[1], comfort_mode=[0], zone_arguments={'Block1:Zone2': ASHRAE_55}))
    expected = _programs(idf)['SetVST']
    _of_the_development(idf)
    earlier = _programs(idf)['SetVST']
    assert earlier != expected
    # It stays as it is while the code of its comfort standards does
    assert not _modify(idf, comfort_standard=0, category=1, comfort_mode=0, ventilation_setpoint_offset=0.5)
    assert _programs(idf)['SetVST'] == earlier
    # The automatic opening of the windows
    assert not _modify(idf, ventilation_control=4)
    assert _programs(idf)['SetVST'] == pl.with_automatic_opening(earlier, True)
    # With the code of another comfort standard, SetVST is that of this version, and no warning names ESP CTE: only the
    # last timestep of its days changes
    assert pr.standards_with_other_ventilation_setpoint(idf, {0: [0], 2: [3]}) == set()
    messages = _modify(idf, zone_arguments={'Block1:Zone2': dict(comfort_standard=1, category=2, comfort_mode=3)})
    assert not [message for message in messages if 'ventilation setpoint' in message]
    assert _programs(idf)['SetVST'] == pl.with_automatic_opening(expected, True)


@needs_idd
def test_the_outdoor_metric_in_a_model_of_an_earlier_version(tmp_path, monkeypatch):
    # The branch of the custom model with its outdoor metric reaches SetVST of the earlier versions
    from accim.sim.accis import load_idf

    idf = _of_the_development(load_idf(_output_idf(
        tmp_path / 'model', monkeypatch, (1, 10), (1, 11), 'timestep', comfort_standard=[99], category=[80],
        custom_slope=0.31, custom_intercept=17.8, custom_cooling_offset=3.5, custom_heating_offset=-3.5,
        custom_cooling_upper_limit=33.5, custom_cooling_lower_limit=10, custom_heating_upper_limit=33.5,
        custom_heating_lower_limit=10)))
    assert 'elseif ComfStand == 99' not in _programs(idf)['SetVST']
    _modify(idf, custom_outdoor_metric='rmot')
    assert 'elseif ComfStand == 99' in _programs(idf)['SetVST']


# The clock of EnergyPlus and the seasons ---------------------------------------------------------------------------

#: The conditions on the clock in the programs of accim, and the timesteps of a day in which they have to be true, with
#: the end of the timestep in hours and the length of a timestep
CONDITIONS = {
    'CurrentTime > 6': lambda hour, step: hour > 6.001,
    'CurrentTime >= 7': lambda hour, step: hour > 6.999,
    **{f'CurrentTime < {end}': (lambda hour, step, end=end: hour < end - 0.001) for end in (7, 8, 15, 16, 23, 24)},
    # The end of an hour, and the first timestep of the day (the daily means of the outdoor temperature)
    'Minute > 59.5': lambda hour, step: abs(hour - round(hour)) < 0.001,
    FIRST_TIMESTEP: lambda hour, step: abs(hour - step) < 0.001,
}


def test_the_conditions_on_the_clock_are_those_of_the_programs():
    # Every condition on the hour that the programs of accim have is one of those that the next test looks at
    model = SimpleNamespace(ems_names=['Zone1'], ems_zones=['Zone1'], is_mixed_mode=True, script_type='vrf_mm',
                            windows=['Zone1_Win'], window_zones=['Zone1'])
    lines = [line for _, own in accis_programs(model) for line in own] + building_program_lines(30)
    found = {match for line in lines for match in re.findall(r'(?:CurrentTime|Hour|Minute)\b\s*[<>=]+\s*[\d.]+', line)}
    assert found - {'Hour == 0'} == set(CONDITIONS) - {FIRST_TIMESTEP}


def _ems_of_energyplus(folder, run_period, timesteps, variables):
    """The values of some variables of a program of the EMS in each timestep of a run period, at the calling point of
    the ACCIS, in a small example of EnergyPlus 25.1 with daylight saving time from 31 March.

    :param variables: The lines of the program that set each variable.
    """
    energyplus = find_energyplus('25.1')
    text = re.sub(r'!.*', '', (energyplus / 'ExampleFiles' / '1ZoneUncontrolled.idf').read_text(encoding='latin-1'))
    left_out = ('timestep', 'runperiod', 'runperiodcontrol:daylightsavingtime', 'sizingperiod:designday',
                'simulationcontrol', 'output:')
    objects = [own.strip() for own in text.split(';') if own.strip() and not own.strip().lower().startswith(left_out)]
    objects += [f'Timestep,{timesteps}', 'SimulationControl,No,No,No,No,Yes', f'RunPeriod,run,{run_period},,No,No',
                'RunPeriodControl:DaylightSavingTime,3/31,10/27',
                'EnergyManagementSystem:ProgramCallingManager,Clock,BeginTimestepBeforePredictor,Clock',
                'EnergyManagementSystem:Program,Clock,' + ','.join(itertools.chain(*variables.values()))]
    for name in variables:
        objects += [f'EnergyManagementSystem:GlobalVariable,{name}',
                    f'EnergyManagementSystem:OutputVariable,{name},{name},Averaged,ZoneTimestep',
                    f'Output:Variable,*,{name},Timestep']
    (folder / 'in.idf').write_text(';\n'.join(objects) + ';\n', encoding='latin-1')
    result = subprocess.run([str(energyplus / 'energyplus.exe'), '-w', str(EPW), '-d', str(folder / 'out'), '-p', 'run',
                             '-s', 'C', '-r', str(folder / 'in.idf')], capture_output=True, text=True, cwd=folder)
    assert result.returncode == 0, result.stdout[-2000:]
    data = pd.read_csv(folder / 'out' / 'run.csv')
    data.columns = [column.split(':')[-1].split(' ')[0] for column in data.columns]
    return data


@needs_energyplus
@pytest.mark.parametrize('timesteps', [1, 6, 60])
def test_the_clock_of_the_ems_in_energyplus(tmp_path, timesteps):
    # In two days, with daylight saving time from the second one: no timestep is on the wrong side of a condition by its
    # rounding, whatever the timesteps per hour are
    names = [f'Flag{number}' for number in range(len(CONDITIONS))]
    data = _ems_of_energyplus(tmp_path, '3,30,2002,3,31,2002', timesteps, {
        'Saving': ['set Saving = DaylightSavings'], 'EndTime': ['set EndTime = CurrentTime'],
        **{name: [f'set {name} = 0', f'if {condition}', f'set {name} = 1', 'endif']
           for name, condition in zip(names, CONDITIONS)}})
    hours = [hour for _ in range(2) for hour in _hours(timesteps)]
    assert data['EndTime'].tolist() == pytest.approx(hours, abs=1e-6)
    # The clock is that of the standard time in the second day, with daylight saving time
    assert data['Saving'].tolist() == [0] * (24 * timesteps) + [1] * (24 * timesteps)
    for name, (condition, expected) in zip(names, CONDITIONS.items()):
        assert data[name].tolist() == [expected(hour, 1 / timesteps) for hour in hours], condition


@needs_energyplus
def test_the_days_of_the_ems_over_the_new_year_in_energyplus(tmp_path):
    # A cooling season of the southern hemisphere, which goes on in the next year. At 24:00 the day is the one that ends
    data = _ems_of_energyplus(tmp_path, '12,30,2001,1,2,2002', 6, {
        'Day': ['set Day = DayOfYear'],
        'CoolingSeason': ['set CoolSeasonStart = 305', 'set CoolSeasonEnd = 91', *COOLING_SEASON_LINES]})
    assert data['Day'].tolist() == [day for day in (364, 365, 1, 2) for _ in range(24 * 6)]
    assert data['CoolingSeason'].tolist() == [1] * len(data)


@pytest.mark.parametrize('start, end, days', [
    ('01/05', '01/10', [*range(121, 274)]),
    # In the southern hemisphere, it goes on in the next year
    ('01/11', '01/04', [*range(1, 91), *range(305, 366)]),
    ('31/12', '02/01', [1, 365]), ('01/01', '31/12', [*range(1, 365)]),
    # Without days: the zones are always out of the cooling season
    ('01/05', '01/05', [])])
def test_the_days_of_the_cooling_season(start, end, days):
    erl = _interpreter({'Season': list(COOLING_SEASON_LINES)})
    for name, value in input_values(dict(cooling_season_start=start, cooling_season_end=end)).items():
        erl.set(name, value)
    erl.set('CoolingSeason', 0)
    found = []
    for day in (*range(300, 366), *range(1, 366)):
        erl.set('DayOfYear', day)
        erl.run('Season')
        found.append((day, erl.get('CoolingSeason')))
    assert sorted({day for day, season in found if season == 1}) == days
    assert sorted({day for day, season in found if season == 0}) == [n for n in range(1, 366) if n not in days]
