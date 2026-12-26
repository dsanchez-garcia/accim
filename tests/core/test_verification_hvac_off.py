"""Tests for check 2 of :func:`accim.utils.verification.verify_accim_simulation` with the option
``hvac_off_with_windows_open`` of the ACCIS (:mod:`accim.sim.ems.hvac_off`): in the zones that have it, the thermostat
has no setpoints and the HVAC system neither heats nor cools in the timesteps in which one of their windows has an
opening (``Check2_NoSetpoints`` and ``Check2_CoilsOff``, :func:`accim.utils.verification._hvac_off_mismatches`), and
it has its setpoints back in the others (``Check2_SetpointsBack``, since 2026-12-26).

Until 2026-12-24 nothing of the verification looked at it: check 2 follows the opening of the windows, which the
option does not change, so a model whose program ApplyHVACoff_<zone> did nothing passed."""
import warnings

import numpy as np
import pytest

from accim.utils import verification

from .test_verification import EPW, ZONES, _add_accis, _energyplus, _frame, _run_energyplus, _timestamps

needs_energyplus = pytest.mark.skipif(_energyplus() is None or not EPW.exists(),
                                      reason='needs EnergyPlus 25.1 and the sample files of the repository')
#: Mixed mode with EN 16798-1 and the opening factor by the temperature difference
ARGUMENTS = dict(script_type='vrf_mm', comfort_standard=[1], category=[2], comfort_mode=[3], hvac_mode=[2],
                 ventilation_control=[2])
OPTION = {'Block1:Zone1': {'hvac_off_with_windows_open': True}}
HEADER = '--- Check 2: Neither heating nor cooling while the windows are open'


def _own_lines(output):
    """The lines that the check of the option prints in the summary of verify_accim_simulation."""
    lines, own = [], False
    for line in output.splitlines():
        if line.startswith('---'):
            own = line.startswith(HEADER)
        elif not line.strip():
            own = False
        elif own:
            lines.append(line)
    return lines


def _verify(tmp_path, building, capsys, begin=(2, 26), end=(2, 28)):
    eso, model = _run_energyplus(tmp_path, building, begin, end)
    capsys.readouterr()
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        result = verification.verify_accim_simulation(str(eso), str(model), eplus_install_dir=str(_energyplus()))
    return result, _own_lines(capsys.readouterr().out), eso, model


def test_the_models_without_the_option_have_no_such_check(tmp_path):
    # Without the option, with it in another HVAC mode than 2 (in which it does nothing) and without outputs at
    # timestep frequency (check 2 of the windows says so), the check has nothing to say
    frame = _frame(_timestamps(begin='05/01', days=1), {('Environment', 'Site Outdoor Air Drybulb Temperature', 'C'):
                                                         np.zeros(144)})
    (tmp_path / 'a').mkdir()
    building = _add_accis(tmp_path / 'a', 'timestep', None, **ARGUMENTS)
    assert verification._hvac_off_mismatches(building, {'Timestep': frame}, 1e-3) == ([], [])
    (tmp_path / 'b').mkdir()
    building = _add_accis(tmp_path / 'b', 'timestep', OPTION, **dict(ARGUMENTS, hvac_mode=[1], ventilation_control=[0]))
    assert verification._hvac_off_mismatches(building, {'Timestep': frame}, 1e-3) == ([], [])
    (tmp_path / 'c').mkdir()
    building = _add_accis(tmp_path / 'c', 'timestep', OPTION, **ARGUMENTS)
    assert verification._hvac_off_mismatches(building, {'Hourly': frame}, 1e-3) == ([], [])
    assert verification._hvac_off_mismatches(building, {}, 1e-3) == ([], [])
    # With the option and outputs at timestep frequency that are not those of its windows, it says what it lacks, as
    # the other checks say it, and only of the zone with the option
    mismatches, lines = verification._hvac_off_mismatches(building, {'Timestep': frame}, 1e-3)
    assert mismatches == [] and len(lines) == 2
    assert lines[1].startswith(f"  '{ZONES[0]}': not checked, without the output 'AFN Surface Venting Window or Door ")
    assert verification._NOT_CHECKED.search(lines[1])


@needs_energyplus
def test_the_check_of_the_option_in_energyplus(tmp_path, capsys):
    # The sample model with the option in one of its two zones, three days of February in Seville (those of the test
    # of the option, in which the coils of both zones have load and the windows of both open), with the detailed
    # outputs: what the EMS read after each timestep with a window open
    from accim.sim.accis import load_idf

    (tmp_path / 'a').mkdir()
    building = _add_accis(tmp_path / 'a', 'timestep', OPTION, output_type='detailed', **ARGUMENTS)
    result, lines, eso, model = _verify(tmp_path / 'a', building, capsys)
    assert result.empty and result.attrs['compared'] and not result.attrs['not_checked']
    assert len(lines) == 6 and all(f"'{ZONES[0]}'" in line for line in lines[1:])
    for line, text in zip(lines[1:], ("Check2_NoSetpoints (the heating setpoint of its thermostat (°C) while",
                                      "Check2_NoSetpoints (the cooling setpoint of its thermostat (°C) while",
                                      "Check2_SetpointsBack (the heating setpoint of its thermostat (°C) with all",
                                      "Check2_SetpointsBack (the cooling setpoint of its thermostat (°C) with all",
                                      "Check2_CoilsOff (the rates of its coils (W) that the EMS read after each")):
        assert text in line and ': 0 mismatch(es) in ' in line, line
        assert int(line.split(': 0 mismatch(es) in ')[1].split()[0]) > 20
    # Without what the EMS read (the standard outputs), the means of the outputs of its coils in those timesteps;
    # without them too, and without the setpoints or the opening of a window, it says what it could not check
    frame = verification.read_eso_using_readvarseso(eso_file_path=str(eso), eplus_install_dir=str(_energyplus()),
                                                    only_run_period=True, cleanup=False)['data']['Timestep']
    loaded = load_idf(model)

    def without(*texts):
        dropped = [column for column in frame.columns
                   if any(text.upper() in f'{column[0]}:{column[1]}'.upper() for text in texts)]
        assert dropped, texts
        return verification._hvac_off_mismatches(loaded, {'Timestep': frame.drop(columns=dropped)}, 1e-3)

    mismatches, lines = without('Read by the EMS')
    assert mismatches == [] and len(lines) == 6
    assert 'Check2_CoilsOff (the rates of its coils (W) while one of its windows has an opening): 0 mis' in lines[5]
    back = f"  '{ZONES[0]}' Check2_SetpointsBack: not checked, without the output "
    for texts, expected in ((('Read by the EMS', 'Coil Total Cooling Rate', 'Coil Heating Rate'),
                             [f"  '{ZONES[0]}' Check2_CoilsOff: not checked, without what the EMS read"]),
                            ((f'ACST_Sch_{ZONES[0]}:Schedule Value',),
                             [f"  '{ZONES[0]}' Check2_NoSetpoints: not checked, without the output 'Schedule Value'",
                              f"{back}'Schedule Value' of 'ACST_Sch_{ZONES[0]}' at timestep"]),
                            ((f'Adaptive Heating Setpoint Temperature_{ZONES[0]}',),
                             [f"{back}'Adaptive Heating Setpoint Temperature_{ZONES[0]}' at timestep frequency (the "
                              f"heating setpoint of its thermostat)."]),
                            ((f'People Occupant Count_{ZONES[0]}', 'Zone People Occupant Count'),
                             [f"{back}'People Occupant Count_{ZONES[0]}' at timestep frequency (the {side} setpoint of "
                              f"its thermostat)." for side in ('heating', 'cooling')]),
                            (('BLOCK1:ZONE1_WALL_2_0_0_0_0_0_WIN:AFN Surface Venting',),
                             [f"  '{ZONES[0]}': not checked, without the output 'AFN Surface Venting"])):
        mismatches, lines = without(*texts)
        unchecked = [line for line in lines if 'not checked' in line]
        assert mismatches == [] and len(unchecked) == len(expected), (texts, unchecked)
        for line, start in zip(unchecked, expected):
            assert line.startswith(start) and verification._NOT_CHECKED.search(line), texts

    # The program that does nothing (its two lines of the setpoints taken out): the thermostat keeps its setpoints
    # with the windows open, the coils work with them open, and the check tells of both
    from accim.sim.ems.programs import set_program_lines

    (tmp_path / 'b').mkdir()
    building = _add_accis(tmp_path / 'b', 'timestep', OPTION, output_type='detailed', **ARGUMENTS)
    program = building.getobject('EnergyManagementSystem:Program', f'ApplyHVACoff_{ZONES[0]}')
    lines = [str(value).strip() for value in program.fieldvalues[2:] if str(value).strip()]
    kept = [line for line in lines if line not in (f'set ACST_Act_{ZONES[0]} = 100', f'set AHST_Act_{ZONES[0]} = -100')]
    assert len(kept) == len(lines) - 2
    set_program_lines(program, kept)
    result, lines, _, _ = _verify(tmp_path / 'b', building, capsys)
    assert set(result['check']) == {'Check2_NoSetpoints', 'Check2_CoilsOff'}
    assert set(result['zone_or_window']) == {ZONES[0]}
    assert (result['check'] == 'Check2_NoSetpoints').sum() > 40 and (result['check'] == 'Check2_CoilsOff').sum() > 0

    # The program that takes the setpoints away and never gives them back: the thermostat has none with the windows
    # open, as it should, nor with them closed, and the zone is neither heated nor cooled again. Nothing looked at it
    # until 2026-12-26
    (tmp_path / 'c').mkdir()
    building = _add_accis(tmp_path / 'c', 'timestep', OPTION, output_type='detailed', **ARGUMENTS)
    program = building.getobject('EnergyManagementSystem:Program', f'ApplyHVACoff_{ZONES[0]}')
    lines = [str(value).strip() for value in program.fieldvalues[2:] if str(value).strip()]
    never = [line.replace('= roundedACST', '= 100').replace('= roundedAHST', '= -100') for line in lines]
    assert sum(line != other for line, other in zip(lines, never)) == 2
    set_program_lines(program, never)
    result, lines, _, _ = _verify(tmp_path / 'c', building, capsys)
    assert set(result['check']) == {'Check2_SetpointsBack'} and set(result['zone_or_window']) == {ZONES[0]}
    assert set(result['value_found']) == {-100.0, 100.0} and len(result) > 100


@needs_energyplus
def test_the_setpoints_of_a_design_day_of_the_run_period(tmp_path, capsys):
    # On a day of the run period that has the type of a design day (RunPeriodControl:SpecialDays), the EMS closes the
    # windows and gives the zones their setpoints, occupied or not. The check expected none in the timesteps without
    # occupants, and reported each one of them (the review of 2026-12-26)
    from accim.sim.accis import load_idf

    building = _add_accis(tmp_path, 'timestep', OPTION, **ARGUMENTS)
    building.newidfobject('RunPeriodControl:SpecialDays', Name='Design day', Start_Date='2/27', Duration=1,
                          Special_Day_Type='WinterDesignDay')
    for key, variable in (('ACCIS Design Days', 'Schedule Value'), ('People Block1:Zone1', 'People Occupant Count')):
        building.newidfobject('Output:Variable', Key_Value=key, Variable_Name=variable, Reporting_Frequency='Timestep')
    result, _, eso, model = _verify(tmp_path, building, capsys)
    assert result.empty and not result.attrs['not_checked']
    frame = verification.read_eso_using_readvarseso(eso_file_path=str(eso), eplus_install_dir=str(_energyplus()),
                                                    only_run_period=True, cleanup=False)['data']['Timestep']
    loaded = load_idf(model)

    def back(*dropped):
        """The lines of the setpoints without some outputs, and the timesteps compared in each one."""
        columns = [column for column in frame.columns if f'{column[0]}:{column[1]}'.upper() in dropped]
        assert len(columns) == len(dropped)
        mismatches, lines = verification._hvac_off_mismatches(loaded, {'Timestep': frame.drop(columns=columns)}, 1e-3)
        lines = [line for line in lines if 'Check2_SetpointsBack' in line]
        assert mismatches == [] and len(lines) == 2
        return lines, [int(line.split(': 0 mismatch(es) in ')[1].split()[0]) for line in lines]

    lines, compared = back()
    assert not [line for line in lines if 'design days' in line]
    # The occupants of the zone, by the output of its sensor if that of the EMS is not in the outputs
    assert back('EMS:PEOPLE OCCUPANT COUNT_BLOCK1_ZONE1') == (lines, compared)
    # Without the output that tells those days, which accim does not add, the timesteps without occupants are not
    # compared, and the lines say it
    lines, fewer = back('ACCIS DESIGN DAYS:SCHEDULE VALUE')
    assert all(0 < few < many for few, many in zip(fewer, compared))
    assert all('the model has design days in its run period (RunPeriodControl:SpecialDays)' in line for line in lines)


@needs_energyplus
def test_the_check_of_the_option_with_another_hvac_system_in_energyplus(tmp_path, capsys):
    # The model with PTACs of the golden master (script type 'ex_mm'), ten days of November with the detailed outputs:
    # what the EMS reads there is the load to the setpoints of the thermostats, which is what they ask of their PTACs,
    # and the lines of Check2_CoilsOff say what that cannot see. (That load is 0 by construction once the thermostat
    # has no setpoints, so with it the line cannot fail by itself: the third review of 2026-12-24)
    from accim.sim.accis import add_accis_to_idf, load_idf, modify_accis

    from .golden_master import runner

    building = load_idf(str(runner.copy_input_model('exptac', tmp_path)))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(building, script_type='ex_mm', output_type='detailed', output_frequencies=['timestep'],
                         keep_existing_outputs=False, setpoint_type='temperature', verbose=False)
        modify_accis(building, hvac_mode=2, ventilation_control=2, hvac_off_with_windows_open=True)
    result, lines, _, _ = _verify(tmp_path, building, capsys, (11, 1), (11, 10))
    assert result.empty and result.attrs['compared'] and not result.attrs['not_checked']
    assert len(lines) == 11
    assert sum('Check2_SetpointsBack' in line and ': 0 mismatch(es) in ' in line for line in lines) == 4
    coils = [line for line in lines if 'Check2_CoilsOff' in line]
    assert len(coils) == 2 and all(f"'{zone}'" in line for zone, line in zip(sorted(ZONES), sorted(coils)))
    for line in coils:
        assert ('Check2_CoilsOff (the load to the setpoints of its thermostat (W) that the EMS read after each '
                'timestep in which one of its windows has an opening): 0 mismatch(es) in ') in line, line
        assert line.endswith(verification._LOAD_NOTE)
        assert int(line.split(': 0 mismatch(es) in ')[1].split()[0]) > 50
