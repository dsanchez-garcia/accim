"""Tests for accim.sim.pmv_index, the engine of the setpoints based on indices derived from the PMV, and for the
setpoints of the PMV (accim.sim.apmv.apply_pmv_setpoints).

apply_apmv_setpoints calls the engine with the index 'apmv'; the golden master (s07 and s08) checks that its output
IDFs did not change. The EMS programs are run with the Erl interpreter of accim (the rules of the EMS), and the last
test runs the PMV setpoints with both backends of EnergyPlus 25.1.
"""
import shutil
import subprocess
import warnings
from pathlib import Path

import pandas as pd
import pytest

from accim.energyplus import find_energyplus
from accim.sim import apmv
from accim.sim.accis import load_idf
from accim.sim.ems.design_days import PROGRAM as CLOSE_WINDOWS
from accim.sim.ems.erl import ErlProgramSet
from accim.sim.ems.setast import COOLING_SEASON_LINES
from accim.sim.energyplus_api import read_ems, run_simulations
from accim.sim.hvac.schedules import DESIGN_DAY_SCHEDULE
from accim.sim.pmv_index import PMV_INDICES, apply_pmv_index_setpoints, arguments_table, get_pmv_index

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
SAMPLE_EPW = (REPO / 'accim' / 'sample_files' / 'jupyter_notebooks' / 'parametric_and_optimisation_examples'
              / 'Seville.epw')
ZONES = ('Block1_Zone1', 'Block1_Zone2')
TIMESTEP = 0.25


def _model(tmp_path):
    """The sample model with two zones (EnergyPlus 25.1), read by eppy."""
    if find_energyplus('25.1', required=False) is None or not SAMPLE_IDF.exists():
        pytest.skip('needs EnergyPlus 25.1 (its IDD) and the sample IDF of the repository')
    path = tmp_path / 'TestModel.idf'
    shutil.copy(SAMPLE_IDF, path)
    return load_idf(path)


def _programs(building):
    return {p.Name: [str(line).strip() for line in p.fieldvalues[2:]]
            for p in building.idfobjects['EnergyManagementSystem:Program']}


def _erl(building):
    """The EMS programs of a model, compiled by the Erl interpreter, and those run at the beginning of each timestep,
    in their order."""
    ems = read_ems(building)
    erl = ErlProgramSet(ems.programs, global_variables=ems.global_names(), actuators=[a[0] for a in ems.actuators])
    erl.strict = True
    programs = [program for _, calling_point, names in ems.calling_managers
                if calling_point == 'BEGINTIMESTEPBEFOREPREDICTOR' for program in names]
    return erl, programs


def _timestep(erl, programs, day, pmv, occupants, design_day=0):
    """Run the programs of a timestep with the same PMV and occupants in both zones."""
    erl.set('DayOfYear', day)
    erl.set('ZoneTimeStep', TIMESTEP)
    erl.set('DesignDay', design_day)
    for zone in ZONES:
        erl.set(f'PMV_{zone}', pmv)
        erl.set(f'People_Occupant_Count_{zone}', occupants)
    for program in programs:
        erl.run(program)


def test_the_indices():
    assert {'apmv', 'pmv'} <= set(PMV_INDICES)
    assert get_pmv_index('aPMV') is PMV_INDICES['apmv']
    with pytest.raises(ValueError, match="'athb' is not an index derived from the PMV"):
        get_pmv_index('athb')


def test_the_parameters_of_the_index_are_checked(tmp_path):
    building = _model(tmp_path)
    with pytest.raises(ValueError, match=r"\['lambda'\] are not parameters of the index 'apmv'"):
        apply_pmv_index_setpoints(building, 'apmv', {'lambda': 0.3}, verbose=False)
    with pytest.raises(ValueError, match="of the index 'pmv', whose parameters are none"):
        apply_pmv_index_setpoints(building, 'pmv', {'adaptive_coefficient_cooling': 0.3}, verbose=False)
    # Nothing was added to the model
    assert not building.idfobjects['EnergyManagementSystem:Program']


def test_apply_apmv_setpoints_is_the_engine_with_the_apmv(tmp_path):
    arguments = dict(output_frequencies=['hourly', 'timestep'], pmv_cooling_setpoint={'Block1:Zone2': 0.7},
                     heating_setpoint_tolerance_heating_season=0.2, cooling_season_start='01/06',
                     cooling_season_end='15/09', verbose=False)
    first = _model(tmp_path)
    apmv.apply_apmv_setpoints(first, adaptive_coefficient_cooling={'Block1:Zone1': 0.3},
                              adaptive_coefficient_heating=-0.2, **arguments)
    second = _model(tmp_path)
    apply_pmv_index_setpoints(second, 'apmv', dict(adaptive_coefficient_cooling={'Block1:Zone1': 0.3},
                                                   adaptive_coefficient_heating=-0.2), **arguments)

    assert first.idfstr() == second.idfstr()
    lines = _programs(first)['set_zone_input_data_Block1_Zone2']
    # The zones missing in the dictionaries take the default_* arguments
    assert lines[:4] == ['set adap_coeff_cooling_Block1_Zone2 = 0.4', 'set adap_coeff_heating_Block1_Zone2 = -0.2',
                         'set pmv_cooling_sp_Block1_Zone2 = 0.7', 'set pmv_heating_sp_Block1_Zone2 = -0.5']


def test_a_setpoint_on_the_other_side_of_the_scale_is_neutral_with_a_warning(tmp_path):
    # Finding RES-16 of the review of 2026-12-22: a deliberate guard, which gave 0 without telling it
    building = _model(tmp_path)
    with pytest.warns(UserWarning) as caught:
        apmv.apply_pmv_setpoints(building, pmv_cooling_setpoint=0.8,
                                 pmv_heating_setpoint={'Block1:Zone1': 0.2, 'Block1:Zone2': -0.1}, verbose=False)
    [message] = [str(w.message) for w in caught if 'neutral' in str(w.message)]
    # -0.1 with its tolerance, 0.1, is 0
    assert message.startswith("The heating setpoint (pmv_heating_setpoint) of the zones ['Block1:Zone1'] is above 0")
    erl, programs = _erl(building)
    _timestep(erl, programs, day=15, pmv=0.0, occupants=1)
    assert erl.get('PMV_H_SP_act_Block1_Zone1') == 0
    assert erl.get('PMV_H_SP_act_Block1_Zone2') == 0
    assert erl.get('PMV_C_SP_act_Block1_Zone1') == pytest.approx(0.7)

    with pytest.warns(UserWarning, match=r'cooling setpoint .* is below 0'):
        apmv.apply_pmv_setpoints(_model(tmp_path), pmv_cooling_setpoint=-0.1, verbose=False)


def test_the_meters_are_added_once_without_a_warning(tmp_path):
    # They were added once for each frequency, with a warning for each repeated one
    building = _model(tmp_path)
    building.removeallidfobjects('Output:Meter')
    building.removeallidfobjects('Output:Variable')
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        apmv.apply_pmv_setpoints(building, output_frequencies=['hourly', 'daily'], verbose=False)
    assert not [w for w in caught if 'already exists' in str(w.message)]
    meters = [(m.Key_Name, m.Reporting_Frequency) for m in building.idfobjects['Output:Meter']]
    assert len(meters) == len(set(meters)) == 16


def test_the_pmv_setpoints_have_the_ems_objects_of_the_pmv(tmp_path):
    building = _model(tmp_path)
    apmv.apply_pmv_setpoints(building, pmv_cooling_setpoint=0.7, pmv_heating_setpoint=-0.7, verbose=False)

    programs = _programs(building)
    # No monitor: the index is the PMV of the zone, its sensor. The zones are in the order of their People objects
    zones = [name[len('set_zone_input_data_'):] for name in programs if name.startswith('set_zone_input_data_')]
    assert sorted(zones) == sorted(ZONES)
    assert list(programs) == ['set_cooling_season_input_data', 'set_cooling_season'] + [
        name for zone in zones
        for name in (f'set_zone_input_data_{zone}', f'apply_PMV_{zone}', f'count_PMV_comfort_hours_{zone}')] + [
        'CloseWindowsOnDesignDays']
    assert programs['set_zone_input_data_Block1_Zone1'] == [
        'set pmv_cooling_sp_Block1_Zone1 = 0.7', 'set pmv_heating_sp_Block1_Zone1 = -0.7',
        'set tolerance_cooling_sp_cooling_season_Block1_Zone1 = -0.1',
        'set tolerance_cooling_sp_heating_season_Block1_Zone1 = -0.1',
        'set tolerance_heating_sp_cooling_season_Block1_Zone1 = 0.1',
        'set tolerance_heating_sp_heating_season_Block1_Zone1 = 0.1',
    ]
    apply_lines = programs['apply_PMV_Block1_Zone1']
    assert 'set PMV_H_SP_act_Block1_Zone1 = PMV_H_SP_Block1_Zone1' in apply_lines
    assert 'set PMV_C_SP_act_Block1_Zone1 = PMV_C_SP_Block1_Zone1' in apply_lines
    assert not any('adap_coeff' in line for line in apply_lines)
    assert programs['count_PMV_comfort_hours_Block1_Zone1'][0] == 'if PMV_Block1_Zone1 < PMV_H_SP_noTol_Block1_Zone1'
    global_variables = {gv.Erl_Variable_1_Name for gv in building.idfobjects['EnergyManagementSystem:GlobalVariable']}
    assert 'PMV_Block1_Zone1' not in global_variables and 'PMV_H_SP_noTol_Block1_Zone1' in global_variables
    outputs = {o.Name: o.EMS_Variable_Name for o in building.idfobjects['EnergyManagementSystem:OutputVariable']}
    assert outputs['PMV_Block1_Zone1'] == 'PMV_Block1_Zone1'
    assert outputs['PMV Cooling Setpoint No Tolerance_Block1_Zone1'] == 'PMV_C_SP_noTol_Block1_Zone1'
    assert not any(name.startswith(('Adaptive Coefficient', 'aPMV')) for name in outputs)
    managers = [m.Program_Name_1 for m in building.idfobjects['EnergyManagementSystem:ProgramCallingManager']]
    assert managers == list(programs)


@pytest.mark.parametrize('days', [('01/05', 121), (1, 1), ('31/12', '31/12')])
def test_a_cooling_season_without_days(tmp_path, days):
    # The same first and last day: no cooling season, as in the ACCIS. Until 2026-12-31 no line gave CoolingSeason a
    # value then, and EnergyPlus stopped at the first timestep ("used in expression has not been initialized")
    building = _model(tmp_path)
    apmv.apply_epmv_setpoints(building, expectancy_factor=0.7, cooling_season_start=days[0], cooling_season_end=days[1],
                              cooling_setpoint_tolerance_heating_season=-0.2, verbose=False)
    # The program has the lines of any other season after it, for whoever changes the days in the IDF
    lines = _programs(building)['set_cooling_season']
    assert lines == ['set CoolingSeason = 0', *COOLING_SEASON_LINES]
    erl, programs = _erl(building)
    for day in (1, 121, 200, 365):
        _timestep(erl, programs, day=day, pmv=0.3, occupants=1)
        assert erl.get('CoolingSeason') == 0
        for zone in ZONES:
            # The setpoint and the tolerance of the heating season, in which the expectancy factor is 1
            assert erl.get(f'PMV_C_SP_act_{zone}') == pytest.approx(0.3)

    building = _model(tmp_path)
    apmv.apply_epmv_setpoints(building, verbose=False)
    assert _programs(building)['set_cooling_season'] == list(COOLING_SEASON_LINES)


def _own_hvac_model(tmp_path, name='osmofficeex'):
    """A model of the golden master with its own HVAC systems (EnergyPlus 25.1): a small office with five zones."""
    from tests.core.golden_master import runner

    if find_energyplus('25.1', required=False) is None:
        pytest.skip('needs EnergyPlus 25.1 (its IDD)')
    return load_idf(runner.copy_input_model(name, tmp_path))


def _messages(caught):
    return [str(warning.message) for warning in caught if warning.category is UserWarning]


def test_on_the_design_days_the_zones_have_their_setpoints_without_occupants(tmp_path):
    # Until 2026-12-26 they had none (-100 and 100) while they had no occupants, on the design days too: EnergyPlus
    # sized the heating of the models without occupants on their winter design day to little or nothing
    building = _model(tmp_path)
    apmv.apply_pmv_setpoints(building, verbose=False)
    [sensor] = [s for s in building.idfobjects['EnergyManagementSystem:Sensor'] if s.Name == 'DesignDay']
    assert sensor.OutputVariable_or_OutputMeter_Index_Key_Name == DESIGN_DAY_SCHEDULE
    assert building.getobject('Schedule:Compact', DESIGN_DAY_SCHEDULE) is not None
    erl, programs = _erl(building)
    for occupants, design_day, expected in ((0, 0, (-100, 100)), (2, 0, (-0.4, 0.4)), (0, 1, (-0.4, 0.4)),
                                            (2, 1, (-0.4, 0.4))):
        _timestep(erl, programs, day=15, pmv=0.1, occupants=occupants, design_day=design_day)
        for zone in ZONES:
            assert (erl.get(f'PMV_H_SP_act_{zone}'), erl.get(f'PMV_C_SP_act_{zone}')) == pytest.approx(expected)
            # The hours count the occupied ones only, as before
            assert erl.get(f'occupied_hour_{zone}') == (TIMESTEP if occupants else 0)


def test_a_model_with_a_variable_named_as_the_sensor_of_the_design_days(tmp_path):
    building = _model(tmp_path)
    building.newidfobject('EnergyManagementSystem:GlobalVariable', Erl_Variable_1_Name='designday')
    apmv.apply_pmv_setpoints(building, verbose=False)
    lines = _programs(building)['apply_PMV_Block1_Zone1']
    assert 'if (People_Occupant_Count_Block1_Zone1 > 0) || (DesignDay_2 == 1)' in lines


def test_the_windows_of_the_model_are_closed_on_the_design_days(tmp_path):
    # In full air-conditioning, as those of the ACCIS and of add_vrf_system(); in mixed mode, its programs close them
    building = _model(tmp_path)
    apmv.apply_pmv_setpoints(building, verbose=False)
    lines = _programs(building)[CLOSE_WINDOWS]
    assert lines[0] == 'if DesignDay == 1' and len(lines) == 2 * 6 + 3

    building = _model(tmp_path)
    apmv.add_vrf_system(building, verbose=False)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', UserWarning)
        before = _programs(building)[CLOSE_WINDOWS]
        apmv.apply_pmv_setpoints(building, verbose=False)
        assert _programs(building)[CLOSE_WINDOWS] == before
        building = _model(tmp_path)
        apmv.apply_pmv_setpoints(building, mixed_mode=True, verbose=False)
        assert CLOSE_WINDOWS not in _programs(building)
        # Again without the argument: the model keeps its mixed mode, which has the windows
        apmv.apply_pmv_setpoints(building, verbose=False)
        assert CLOSE_WINDOWS not in _programs(building)


def test_the_windows_of_the_accis_in_mixed_mode_are_its_own(tmp_path):
    from accim.sim.accis import add_accis_to_idf

    building = _model(tmp_path)
    add_accis_to_idf(building, script_type='vrf_mm', setpoint_type='pmv',
                     supply_air_temp_input_method='supply air temperature', output_type='standard',
                     output_frequencies=['hourly'], keep_existing_outputs=False, verbose=False)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        apmv.apply_pmv_setpoints(building, verbose=False)
    assert CLOSE_WINDOWS not in _programs(building)
    assert not [message for message in _messages(caught) if 'design days' in message]
    # The sensor of the design days is that of the ACCIS
    sensors = [str(s.Name) for s in building.idfobjects['EnergyManagementSystem:Sensor']]
    assert sensors.count('DesignDay') == 1 and 'DesignDay_2' not in sensors


def test_a_warning_names_the_zones_without_hvac_systems(tmp_path):
    building = _model(tmp_path)
    assert {c.Zone_Name for c in building.idfobjects['ZoneHVAC:EquipmentConnections']} == {'Block1:Zone1',
                                                                                          'Block1:Zone2'}
    building.removeallidfobjects('ZoneHVAC:EquipmentConnections')
    building.newidfobject('HVACTemplate:Zone:IdealLoadsAirSystem', Zone_Name='BLOCK1:ZONE2')
    with pytest.warns(UserWarning, match='have no HVAC systems') as caught:
        apmv.apply_pmv_setpoints(building, verbose=False)
    [message] = [message for message in _messages(caught) if 'have no HVAC systems' in message]
    assert message.startswith("The zones ['Block1:Zone1'] have no HVAC systems (ZoneHVAC:EquipmentConnections "
                              "objects), and EnergyPlus stops")
    building = _model(tmp_path)
    apmv.add_vrf_system(building, verbose=False)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        apmv.apply_pmv_setpoints(building, verbose=False)
    assert not [message for message in _messages(caught) if 'have no HVAC systems' in message]


@pytest.mark.skipif(find_energyplus('25.1', required=False) is None or not SAMPLE_EPW.exists(),
                    reason='needs EnergyPlus 25.1 and the weather file of the repository')
def test_energyplus_sizes_the_heating_of_the_zones_without_occupants_on_the_winter_design_day(tmp_path):
    """The small office with its own heat pumps, whose zones have no occupants on its winter design day: their design
    heating loads were 0 W with the setpoints of 2026-12-25, and are 0.6 to 2.1 kW now."""
    from accim.sim.accis import units_from_table

    building = _own_hvac_model(tmp_path)
    with units_from_table():
        apmv.set_pmv_input_parameters(building, 110, 0.7, 0.1, 0, verbose=False)
        apmv.apply_pmv_setpoints(building, verbose=False)
        control = building.idfobjects['SimulationControl'][0]
        control.Do_Zone_Sizing_Calculation = 'Yes'
        control.Run_Simulation_for_Sizing_Periods = control.Run_Simulation_for_Weather_File_Run_Periods = 'No'
        building.saveas(str(tmp_path / 'sizing.idf'))
    energyplus = find_energyplus('25.1') / 'energyplus.exe'
    result = subprocess.run([str(energyplus), '-d', str(tmp_path / 'out'), '-w', str(SAMPLE_EPW),
                             str(tmp_path / 'sizing.idf')], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout[-3000:]
    rows = [line.split(',') for line in (tmp_path / 'out' / 'eplusout.eio').read_text(errors='replace').splitlines()]
    heating = [float(row[3]) for row in rows if row[0] == ' Zone Sizing Information' and row[2].strip() == 'Heating']
    assert len(heating) == 5 and min(heating) > 400, heating


def test_the_pmv_setpoints_are_those_of_the_apmv_with_adaptive_coefficients_of_0(tmp_path):
    apmv_model = _model(tmp_path)
    apmv.apply_apmv_setpoints(apmv_model, adaptive_coefficient_cooling=0, adaptive_coefficient_heating=0,
                              verbose=False)
    pmv_model = _model(tmp_path)
    apmv.apply_pmv_setpoints(pmv_model, verbose=False)
    erl_apmv, programs_apmv = _erl(apmv_model)
    erl_pmv, programs_pmv = _erl(pmv_model)

    for day in (30, 180):  # heating and cooling seasons
        for pmv in (-1.2, -0.45, 0.0, 0.45, 0.9):
            for occupants in (0.0, 2.0):
                _timestep(erl_apmv, programs_apmv, day, pmv, occupants)
                _timestep(erl_pmv, programs_pmv, day, pmv, occupants)
                for zone in ZONES:
                    for variable in ('PMV_H_SP_act', 'PMV_C_SP_act', 'comfhour', 'discomfhour_cold',
                                     'discomfhour_heat', 'discomfhour', 'occupied_hour'):
                        assert erl_pmv.get(f'{variable}_{zone}') == erl_apmv.get(f'{variable}_{zone}'), \
                            (day, pmv, occupants, zone, variable)
                    assert erl_pmv.get(f'PMV_C_SP_{zone}') == erl_apmv.get(f'aPMV_C_SP_{zone}')
                    # The PMV setpoints of the thermostats while the zone is occupied (with the tolerances) and not
                    expected = (-0.4, 0.4) if occupants else (-100, 100)
                    assert erl_pmv.get(f'PMV_H_SP_act_{zone}') == pytest.approx(expected[0])
                    assert erl_pmv.get(f'PMV_C_SP_act_{zone}') == pytest.approx(expected[1])
                    # Within the setpoints without tolerance (-0.5 and 0.5), or not
                    assert erl_pmv.get(f'comfhour_{zone}') == (TIMESTEP if abs(pmv) <= 0.5 else 0)


def test_a_setpoint_of_the_apmv_that_no_pmv_has_gives_a_warning(tmp_path):
    # With a coefficient of 0.4, the aPMV of a zone stays below 2.5, however warm it is. A cooling setpoint of 100, for
    # a zone that was to have no cooling, was a PMV setpoint of -2.56 in its thermostat: in June, in Seville, EnergyPlus
    # had the zone at 19 degrees
    building = _model(tmp_path)
    with pytest.warns(UserWarning) as caught:
        apmv.apply_apmv_setpoints(building, pmv_cooling_setpoint={'Block1:Zone1': 0.5},
                                  adaptive_coefficient_cooling={'Block1:Zone1': 0.293},
                                  adaptive_coefficient_heating=-0.5, default_pmv_cooling_setpoint=100,
                                  pmv_heating_setpoint=-3, verbose=False)
    heating, cooling = sorted((str(w.message) for w in caught if 'no PMV has' in str(w.message)), reverse=True)
    assert cooling.startswith("The cooling setpoint (pmv_cooling_setpoint) of the zones ['Block1:Zone2'] is an aPMV "
                              "that no PMV has with their adaptive coefficients")
    assert "(-2.56 in 'Block1:Zone2')" in cooling and 'stays below 1/lambda, 2.5 in' in cooling
    # ... and a heating setpoint of -3, for a zone that was to have no heating, heated it
    assert heating.startswith("The heating setpoint (pmv_heating_setpoint) of the zones ['Block1:Zone")
    assert "(6.44 in 'Block1:Zone" in heating and 'stays above 1/lambda, -2 in' in heating
    erl, programs = _erl(building)
    _timestep(erl, programs, day=200, pmv=0.0, occupants=1)
    assert erl.get('PMV_C_SP_act_Block1_Zone2') == pytest.approx(-2.56, abs=0.005)
    assert erl.get('PMV_C_SP_act_Block1_Zone1') == pytest.approx(0.4 / (1 - 0.293 * 0.4))
    _timestep(erl, programs, day=15, pmv=0.0, occupants=1)
    assert erl.get('PMV_H_SP_act_Block1_Zone2') == pytest.approx(6.44, abs=0.005)

    # What the warning says to do for a zone without control gives no warning, and no control
    building = _model(tmp_path)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        apmv.apply_apmv_setpoints(building, pmv_cooling_setpoint={'Block1:Zone1': 0.5},
                                  default_pmv_cooling_setpoint=100,
                                  pmv_heating_setpoint={'Block1:Zone1': -0.5}, default_pmv_heating_setpoint=-100,
                                  adaptive_coefficient_cooling={'Block1:Zone1': 0.293},
                                  default_adaptive_coefficient_cooling=0, default_adaptive_coefficient_heating=0,
                                  adaptive_coefficient_heating={'Block1:Zone1': -0.293}, verbose=False)
    assert not [w for w in caught if 'no PMV has' in str(w.message)]
    erl, programs = _erl(building)
    _timestep(erl, programs, day=200, pmv=0.0, occupants=1)
    assert erl.get('PMV_C_SP_act_Block1_Zone2') == pytest.approx(99.9)
    assert erl.get('PMV_H_SP_act_Block1_Zone2') == pytest.approx(-99.9)


@pytest.mark.parametrize('by_sign', [False, True])
def test_which_setpoints_of_the_apmv_no_pmv_has(by_sign):
    from accim.sim.pmv_index import _warn_setpoints_beyond_the_apmv

    def warned(cooling_setpoint, heating_setpoint, cooling_coefficient, heating_coefficient):
        """The sides of the setpoints of the warnings for a zone with these arguments."""
        table = arguments_table(['A'], ['A'], [
            ('adaptive_coefficient_cooling', cooling_coefficient, 0.4),
            ('adaptive_coefficient_heating', heating_coefficient, -0.4),
            ('pmv_cooling_setpoint', cooling_setpoint, 0.5), ('pmv_heating_setpoint', heating_setpoint, -0.5),
            *((f'{side}_setpoint_tolerance_{season}_season', 0, 0)
              for side in ('cooling', 'heating') for season in ('cooling', 'heating'))])
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            _warn_setpoints_beyond_the_apmv(table, {'adaptive_coefficient_by': 'pmv_sign' if by_sign else 'season'})
        return [str(w.message).split()[1] for w in caught]

    assert warned(0.5, -0.5, 0.293, -0.293) == []
    assert warned(2.4, -1.9, 0.4, -0.5) == []
    assert warned(2.5, -0.5, 0.4, -0.5) == ['cooling']  # 1 - 0.4*2.5 is 0: the EMS would divide by zero
    assert warned(0.5, -2.5, 0.4, -0.5) == ['heating']
    assert warned(100, -100, 0, 0) == []
    # A cooling setpoint below 0 is not converted (another warning says it)
    assert warned(-3, -3.5, 0.293, -0.1) == []
    # By the season, a coefficient of the heating season above 0 converts the cooling setpoint too; by the sign of the
    # PMV, each setpoint has that of its side
    assert warned(3, -0.5, 0.1, 0.4) == ([] if by_sign else ['cooling'])


def test_the_arguments_of_the_zones_are_numbers(tmp_path):
    # The template of get_input_template_dictionary() with a zone that was not filled: "can only concatenate str (not
    # "float") to str", with the thermostats of the model already changed
    building = _model(tmp_path)
    before = building.idfstr()
    setpoints = {**apmv.get_input_template_dictionary(building), 'Block1:Zone1': 0.5}
    with pytest.raises(ValueError, match=r"^pmv_cooling_setpoint must be a number \(zone 'Block1:Zone2'\), not "
                                         r"'replace-me-with-float-value'\.$"):
        apmv.apply_apmv_setpoints(building, pmv_cooling_setpoint=setpoints, verbose=False)
    with pytest.raises(ValueError, match=r'^pmv_heating_setpoint must be a number, not \[-0\.5\]\.$'):
        apmv.apply_pmv_setpoints(building, pmv_heating_setpoint=[-0.5], verbose=False)
    assert building.idfstr() == before


def test_the_values_of_the_arguments_of_the_zones():
    table = arguments_table(['A', 'B'], ['A', 'B'], [('first', {'A': '0.2'}, 1), ('second', 3, None)])
    assert table[['first', 'second']].values.tolist() == [[0.2, 3], [1, 3]]
    with pytest.raises(ValueError, match="^default_first must be a number, not None"):
        arguments_table(['A', 'B'], ['A', 'B'], [('first', {'A': 0.2}, None)])
    # The names of the zones, for who wrote another one
    with pytest.warns(UserWarning, match=r"keys in 'first' were not found in the model and will be ignored: \['C'\] "
                                         r"\(the names of its zones are \['A', 'B'\]\)"):
        arguments_table(['A', 'B'], ['A', 'B'], [('first', {'A': 0.2, 'C': 1}, 1)])


def test_the_thermostats_that_add_vrf_system_has_added_give_no_warning(tmp_path):
    # add_vrf_system() and then the setpoints, as the guide says it: "Thermal Comfort Thermostat already exists for zone
    # ... Updating configuration." for each zone, of the thermostats that the first one had just added
    building = _model(tmp_path)
    apmv.add_vrf_system(building, verbose=False)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        apmv.apply_apmv_setpoints(building, verbose=False)
    assert not [str(w.message) for w in caught if 'hermostat' in str(w.message)]
    # The setpoints of the model itself are another matter
    building = _model(tmp_path)
    apmv.add_vrf_system(building, verbose=False)
    for thermostat in building.idfobjects['ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint']:
        if 'Zone1' in thermostat.Name:
            thermostat.Fanger_Thermal_Comfort_Cooling_Schedule_Name = 'My PMV'
    with pytest.warns(UserWarning) as caught:
        apmv.apply_apmv_setpoints(building, verbose=False)
    [message] = [str(w.message) for w in caught if 'hermostat' in str(w.message)]
    assert message.startswith("The zone 'Block1:Zone1' has a thermal comfort thermostat already, whose setpoints ")
    assert "'My PMV'" in message


def test_the_setpoints_of_two_indices_are_not_applied_to_a_model(tmp_path):
    building = _model(tmp_path)
    apmv.apply_apmv_setpoints(building, verbose=False)
    with pytest.raises(ValueError, match='already has the setpoints of the aPMV'):
        apmv.apply_pmv_setpoints(building, verbose=False)


def test_the_setpoints_applied_again_say_that_those_of_the_model_stay(tmp_path):
    # The programs of a model that has the setpoints are not written again, so the setpoints of a second call are not
    # applied: one warning says so (before 2026-12-24, only "Program '...' already exists. Skipping." for each object)
    building = _model(tmp_path)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        apmv.apply_apmv_setpoints(building, verbose=False)
    assert not [w for w in caught if 'does not write their EMS programs again' in str(w.message)]
    before = _programs(building)
    with pytest.warns(UserWarning, match=r"already has the setpoints of the aPMV in \['Block1_Zone\d', "
                                         r"'Block1_Zone\d'\]: this call does not write their EMS programs again"):
        apmv.apply_apmv_setpoints(building, pmv_cooling_setpoint=0.3, verbose=False)
    assert _programs(building) == before
    assert 'set pmv_cooling_sp_Block1_Zone1 = 0.5' in before['set_zone_input_data_Block1_Zone1']


def test_the_controls_of_a_thermostat_that_the_setpoints_replace_go_with_it(tmp_path):
    # The model with PTACs of the golden master has an operative temperature control for each thermostat
    # (ZoneControl:Thermostat:OperativeTemperature, which names it). The setpoints replace the thermostats of the
    # occupied zones with thermal comfort ones, and left those controls without their thermostats: EnergyPlus stopped
    # ("invalid ZoneControl:Thermostat reference not found"; the third review of 2026-12-24, in code that was there)
    from .golden_master import runner

    if find_energyplus('25.1', required=False) is None:
        pytest.skip('needs EnergyPlus 25.1 (its IDD)')
    building = load_idf(str(runner.copy_input_model('exptac', tmp_path)))

    def controls():
        thermostats = {str(t.Name).upper() for t in building.idfobjects['ZoneControl:Thermostat']}
        named = [str(c.Thermostat_Name).upper()
                 for c in building.idfobjects['ZoneControl:Thermostat:OperativeTemperature']]
        return thermostats, named

    thermostats, named = controls()
    assert len(named) >= 2 and set(named) <= thermostats
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.apply_pmv_setpoints(building, verbose=False)
    after, kept = controls()
    assert len(after) < len(thermostats) and len(kept) == len(after) and set(kept) <= after
    assert len(building.idfobjects['ZoneControl:Thermostat:ThermalComfort']) == len(thermostats) - len(after)


def test_what_names_a_thermostat_that_the_setpoints_replace(tmp_path):
    # The IDD has four types of objects that name a thermostat. Two go with it (the test above). A demand manager
    # that resets its setpoints stopped EnergyPlus ("invalid Thermostat Name ... not found"), and a fault model of it
    # was ignored without a word (the fourth review of 2026-12-25): an error before anything changes, and a warning
    from .golden_master import runner

    if find_energyplus('25.1', required=False) is None:
        pytest.skip('needs EnergyPlus 25.1 (its IDD)')
    building = load_idf(str(runner.copy_input_model('exptac', tmp_path)))
    thermostat = str(building.idfobjects['ZoneControl:Thermostat'][0].Name)
    manager = building.newidfobject('DemandManager:Thermostats', Name='Daily', Reset_Control='Fixed',
                                    Maximum_Heating_Setpoint_Reset=19, Maximum_Cooling_Setpoint_Reset=26,
                                    Selection_Control='All', Thermostat_1_Name=thermostat.upper())
    before = building.idfstr()
    with pytest.raises(ValueError, match=r"The DemandManager:Thermostats object 'Daily' resets the setpoints of the "
                                         r"thermostats \['" + thermostat.upper()):
        apmv.apply_pmv_setpoints(building, verbose=False)
    assert building.idfstr() == before
    building.removeidfobject(manager)
    building.newidfobject('FaultModel:ThermostatOffset', Name='Offset', Thermostat_Name=thermostat,
                          Reference_Thermostat_Offset=2)
    with pytest.warns(UserWarning, match=r"The FaultModel:ThermostatOffset object 'Offset' is of the thermostat "
                                         rf"'{thermostat}', which these setpoints replace"):
        apmv.apply_pmv_setpoints(building, verbose=False)
    # A manager of the thermostats that stay (those of the zones without occupants, if any) is not in the way
    building = load_idf(str(runner.copy_input_model('exptac', tmp_path)))
    building.newidfobject('DemandManager:Thermostats', Name='Other', Reset_Control='Fixed',
                          Maximum_Heating_Setpoint_Reset=19, Maximum_Cooling_Setpoint_Reset=26,
                          Selection_Control='All', Thermostat_1_Name='A thermostat that is not of these zones')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.apply_pmv_setpoints(building, verbose=False)
    assert len(building.idfobjects['DemandManager:Thermostats']) == 1


def test_two_zones_with_the_same_name_in_the_ems_are_an_error_before_anything_changes(tmp_path):
    # As in the ACCIS: the setpoint schedules of the second one kept their constant value (the review of 2026-12-26)
    building = _model(tmp_path)
    building.newidfobject('Zone', Name='Block1 Zone1')
    [people] = [p for p in building.idfobjects['People'] if p.Name == 'People Block1:Zone1']
    copy = building.copyidfobject(people)
    copy.Name, copy.Zone_or_ZoneList_or_Space_or_SpaceList_Name = 'Others', 'Block1 Zone1'
    before = building.idfstr()
    with pytest.raises(ValueError, match="would have the same name in the EMS objects of accim .*rename one of them"):
        apmv.apply_pmv_setpoints(building, verbose=False)
    assert building.idfstr() == before


def _comfort_models(people):
    return [str(getattr(people, field)).strip() for field in people.fieldnames
            if field.startswith('Thermal_Comfort_Model_') and str(getattr(people, field)).strip()]


def test_the_setpoints_give_the_fanger_model_to_the_people_objects_without_it(tmp_path):
    # EnergyPlus calculates the PMV of the occupants of a People object with the Fanger model only, and the People
    # objects of the model with PTACs of the golden master have no thermal comfort model: with these setpoints alone
    # (set_pmv_input_parameters gives the model to the objects that get a schedule from it), EnergyPlus stopped
    # ("Invalid Output:Variable or Output:Meter Name = ZONE THERMAL COMFORT FANGER MODEL PMV"; found on 2026-12-24)
    from .golden_master import runner

    if find_energyplus('25.1', required=False) is None:
        pytest.skip('needs EnergyPlus 25.1 (its IDD)')
    building = load_idf(str(runner.copy_input_model('exptac', tmp_path)))
    first, second = building.idfobjects['People']
    assert _comfort_models(first) == [] and _comfort_models(second) == []
    # One of them with the models of the ACCIS, which stay where they are
    first.Thermal_Comfort_Model_1_Type, first.Thermal_Comfort_Model_2_Type = 'AdaptiveASH55', 'AdaptiveCEN15251'
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.apply_pmv_setpoints(building, verbose=False)
    assert _comfort_models(first) == ['AdaptiveASH55', 'AdaptiveCEN15251', 'Fanger']
    assert _comfort_models(second) == ['Fanger']

    # An object that has it, in any field and case, does not change; one without an empty field stops the call
    # before anything changes
    (tmp_path / 'full').mkdir()
    building = load_idf(str(runner.copy_input_model('exptac', tmp_path / 'full')))
    first, second = building.idfobjects['People']
    first.Thermal_Comfort_Model_1_Type, first.Thermal_Comfort_Model_2_Type = 'Pierce', 'FANGER'
    fields = [field for field in second.fieldnames if field.startswith('Thermal_Comfort_Model_')]
    assert len(fields) == 7
    for field in fields:
        setattr(second, field, 'Pierce')
    before = building.idfstr()
    with pytest.raises(ValueError, match="has no empty field for the thermal comfort model 'Fanger'"):
        apmv.apply_pmv_setpoints(building, verbose=False)
    assert building.idfstr() == before
    second.Thermal_Comfort_Model_7_Type = ''
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.apply_pmv_setpoints(building, verbose=False)
    assert _comfort_models(first) == ['Pierce', 'FANGER']
    assert _comfort_models(second) == ['Pierce'] * 6 + ['Fanger']


def test_the_parametric_modifiers_find_the_lines_by_the_names_of_their_variables(tmp_path):
    # The parametric module (it needs besos)
    pytest.importorskip('besos')
    from accim.parametric_and_optimisation.funcs_for_besos import param_apmv

    building = _model(tmp_path)
    apmv.apply_pmv_setpoints(building, verbose=False)
    # Before, they wrote the lines 3 and 4, which are those of the aPMV setpoints
    param_apmv.change_pmv_setpoint_all_zones(building, 0.7)
    for zone in ZONES:
        assert _programs(building)[f'set_zone_input_data_{zone}'][:3] == [
            f'set pmv_cooling_sp_{zone} = 0.7', f'set pmv_heating_sp_{zone} = -0.7',
            f'set tolerance_cooling_sp_cooling_season_{zone} = -0.1']
    with pytest.raises(ValueError, match=r'has no line "set adap_coeff_cooling_Block1_Zone\d = \.\.\."'):
        param_apmv.change_adaptive_coeff_all_zones(building, 0.3)

    building = _model(tmp_path)
    apmv.apply_apmv_setpoints(building, verbose=False)
    param_apmv.change_adaptive_coeff_cooling_all_zones(building, 0.35)
    param_apmv.change_pmv_heating_setpoint_all_zones(building, -0.6)
    assert _programs(building)['set_zone_input_data_Block1_Zone1'][:4] == [
        'set adap_coeff_cooling_Block1_Zone1 = 0.35', 'set adap_coeff_heating_Block1_Zone1 = -0.293',
        'set pmv_cooling_sp_Block1_Zone1 = 0.5', 'set pmv_heating_sp_Block1_Zone1 = -0.6']


def _energyplus_with_api(version):
    folder = find_energyplus(version, required=False)
    return folder if folder is not None and (folder / 'pyenergyplus').is_dir() else None


def _column(results, text):
    columns = [c for c in results.columns if text in c]
    assert len(columns) == 1, (text, columns)
    return results[columns[0]]


@pytest.mark.skipif(not (_energyplus_with_api('25.1') and SAMPLE_IDF.exists() and SAMPLE_EPW.exists()),
                    reason='needs EnergyPlus 25.1 (with its Python API) and the sample files of the repository')
def test_the_pmv_setpoints_give_the_same_results_with_both_backends(tmp_path):
    building = _model(tmp_path)
    apmv.add_vrf_system(building, verbose=False)
    apmv.apply_pmv_setpoints(building, output_frequencies=['timestep'], verbose=False)
    # Three days of July, after the sizing of the design days
    run_period = building.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month, run_period.Begin_Year = 7, 1, 2002
    run_period.End_Month, run_period.End_Day_of_Month, run_period.End_Year = 7, 3, 2002
    model = tmp_path / 'model.idf'
    building.saveas(str(model))

    energyplus = _energyplus_with_api('25.1') / 'energyplus.exe'
    ems = subprocess.run([str(energyplus), '-d', str(tmp_path / 'ems'), '-p', 'run', '-s', 'C', '-r', '-x',
                          '-w', str(SAMPLE_EPW), str(model)], capture_output=True, text=True)
    assert ems.returncode == 0, ems.stdout[-3000:]
    results = run_simulations([(model, SAMPLE_EPW, {'output_directory': tmp_path / 'api', 'output_prefix': 'run'})],
                              processes=1)
    assert results[0].success, results[0].error

    ems_results = pd.read_csv(tmp_path / 'ems' / 'run.csv')
    api_results = pd.read_csv(tmp_path / 'api' / 'run.csv')
    # The same results, exactly. Until 2026-11-18 they differed by about 1e-10 C in the zone temperatures (as with
    # accim 1.1.0 and the aPMV), which was put down to the thermal comfort thermostats: the copy of the model that the
    # API simulates was written by eppy, which wrote the coefficients of the curves of the VRF system with 7 significant
    # digits; now it has the text of the numbers of the file (accim.sim.accis.numbers_as_text)
    exact = [c for c in ems_results.columns
             if (c.startswith('EMS:') and not c.startswith('EMS:PMV_')) or 'Schedule Value' in c]
    assert len(exact) == 2 * 9 + 4
    pd.testing.assert_frame_equal(api_results, ems_results, check_exact=True)
    for zone, people in (('Block1_Zone1', 'BLOCK1:ZONE1'), ('Block1_Zone2', 'BLOCK1:ZONE2')):
        # The PMV of each zone, which the EMS reads at the beginning of each timestep, is that of the previous one
        reported = _column(ems_results, f'EMS:PMV_{zone} [')
        pmv = _column(ems_results, f'{people}:Zone Thermal Comfort Fanger Model PMV')
        pd.testing.assert_series_equal(reported.iloc[1:], pmv.shift(1).iloc[1:], check_names=False, rtol=1e-5)
        # While the zone is occupied, the PMV setpoints of its thermostat are -0.4 and 0.4 (with the tolerances)
        cooling = _column(ems_results, f'PMV_C_SP_{people}:Schedule Value')
        assert set(cooling.round(6)) <= {0.4, 100.0} and (cooling == 0.4).any()
