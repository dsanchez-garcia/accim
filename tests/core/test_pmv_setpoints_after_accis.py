"""Tests for the setpoints based on the PMV (:mod:`accim.sim.apmv`) applied to a model of the ACCIS with
``setpoint_type='pmv'``, which has the VRF systems and the Fanger thermostats that they need.

The ACCIS declares the EMS global variables of the cooling season (``CoolingSeason``, ``CoolSeasonStart`` and
``CoolSeasonEnd``), several in each object, and the functions of the setpoints looked for them in the first name of
each object only: they declared them again, and EnergyPlus stopped ("Name conflicts with an existing global variable
name"; found by the review of 2026-12-24, in accim 1.1.0 too). They are declared once now, and the results are those
of the same setpoints after ``add_vrf_system()``."""
import collections
import warnings

import numpy as np
import pytest

from .test_pmv_index import _model
from .test_pmv_mixed_mode import _column, _simulate, needs_energyplus

ACCIS = dict(supply_air_temp_input_method='temperature difference', output_type='standard',
             output_frequencies=['timestep'], energyplus_version='25.1', setpoint_type='pmv', verbose=False)
THERMAL_COMFORT = 'ZoneControl:Thermostat:ThermalComfort'
#: Setpoints whose tolerance depends on the season, with a cooling season that is not that of the ACCIS
SETPOINTS = dict(output_frequencies=['timestep'], verbose=False, pmv_cooling_setpoint=0.4, pmv_heating_setpoint=-0.4,
                 cooling_season_start='01/06', cooling_season_end='15/09',
                 cooling_setpoint_tolerance_cooling_season=-0.1, cooling_setpoint_tolerance_heating_season=-0.2)


def _declared(building):
    """How many times each EMS global variable of a model is declared (EnergyPlus does not tell their cases apart)."""
    return collections.Counter(
        str(name).strip().upper() for declared in building.idfobjects['EnergyManagementSystem:GlobalVariable']
        for name in declared.fieldvalues[1:] if str(name).strip())


@pytest.mark.parametrize('script_type', ['vrf_ac', 'vrf_mm'])
@pytest.mark.parametrize('apply', ['apply_apmv_setpoints', 'apply_epmv_setpoints', 'apply_pmv_setpoints'])
def test_no_ems_global_variable_is_declared_twice(tmp_path, script_type, apply):
    from accim.sim import apmv
    from accim.sim.accis import add_accis_to_idf

    building = _model(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(building, script_type=script_type, **ACCIS)
    before = _declared(building)
    assert {'COOLINGSEASON', 'COOLSEASONSTART', 'COOLSEASONEND'} <= set(before) and max(before.values()) == 1
    managers_before = [str(manager.Name)
                       for manager in building.idfobjects['EnergyManagementSystem:ProgramCallingManager']]
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        getattr(apmv, apply)(building, **SETPOINTS)
    after = _declared(building)
    assert [name for name, count in after.items() if count > 1] == []
    assert len(after) > len(before)
    # ... and the function says that it found those of the season
    messages = [str(warning.message) for warning in caught]
    for name in ('CoolingSeason', 'CoolSeasonEnd', 'CoolSeasonStart'):
        assert f"Global Variable '{name}' already exists. Skipping." in messages
    # The programs of the setpoints, which set those variables for themselves in each timestep, run after those of
    # the ACCIS, which stay where they were
    managers = [str(manager.Name) for manager in building.idfobjects['EnergyManagementSystem:ProgramCallingManager']]
    assert managers[:len(managers_before)] == managers_before
    assert 'set_cooling_season_input_data' in managers[len(managers_before):]


def test_a_variable_declared_with_another_case_or_among_others_is_not_declared_again(tmp_path):
    # EnergyPlus does not tell the cases of the names of the EMS variables apart, and an object can declare several
    from accim.sim import apmv

    building = _model(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.add_vrf_system(building, verbose=False)
    building.newidfobject('EnergyManagementSystem:GlobalVariable', Erl_Variable_1_Name='SomethingElse',
                          Erl_Variable_2_Name='coolingseason')
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        apmv.apply_apmv_setpoints(building, **SETPOINTS)
    declared = _declared(building)
    assert declared['COOLINGSEASON'] == 1 and declared['COOLSEASONSTART'] == 1 and max(declared.values()) == 1
    assert "Global Variable 'CoolingSeason' already exists. Skipping." in [str(w.message) for w in caught]


def _air_volume_of_the_accis(building):
    """What the ACCIS has of the air volume of its zones: its EMS internal variables, its EMS outputs and their
    requests."""
    internals = sorted(str(variable.Name) for variable in building.idfobjects['EnergyManagementSystem:InternalVariable']
                       if str(variable.Name).startswith('ZAV_'))
    outputs = sorted((str(output.Name), str(output.EMS_Variable_Name))
                     for output in building.idfobjects['EnergyManagementSystem:OutputVariable']
                     if str(output.Name).startswith('Zone Air Volume_'))
    requests = sorted((str(output.Variable_Name), str(output.Reporting_Frequency))
                      for output in building.idfobjects['Output:Variable']
                      if str(output.Variable_Name).startswith('Zone Air Volume_'))
    return internals, outputs, requests


def test_the_mixed_mode_on_a_model_of_the_accis_keeps_what_is_of_the_accis(tmp_path):
    # The ACCIS has an EMS internal variable of the air volume of each zone (ZAV_<zone>), which its program
    # SetGeoVar<zone> reads, and the output 'Zone Air Volume_<zone>'. The changeover of the mixed mode had an internal
    # variable and an output with those names, and the mixed mode removed them from the zones without the changeover:
    # EnergyPlus stopped with "ZAV_<zone> has not been initialized" (the third review of 2026-12-24)
    from accim.sim import apmv
    from accim.sim import pmv_mixed_mode as mm
    from accim.sim.accis import add_accis_to_idf

    building = _model(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(building, script_type='vrf_ac', **ACCIS)
    before = _air_volume_of_the_accis(building)
    assert len(before[0]) == 2 and len(before[1]) == 2 and before[2]

    def own():
        return sorted(str(variable.Name) for variable in building.idfobjects['EnergyManagementSystem:InternalVariable']
                      if str(variable.Name).startswith('mm_air_volume_'))

    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        # Without the changeover
        apmv.apply_apmv_setpoints(building, mixed_mode=True, **SETPOINTS)
        assert _air_volume_of_the_accis(building) == before and own() == []
        assert len(mm.mixed_mode_zones(building)) == 2
        # With it in one zone, which gets an internal variable of the mixed mode; the output is that of the ACCIS
        mm.add_mixed_mode(building, changeover_temp_diff={'Block1:Zone1': 2}, verbose=False)
        assert _air_volume_of_the_accis(building) == before and own() == ['mm_air_volume_Block1_Zone1']
        # ... and without it again
        mm.add_mixed_mode(building, verbose=False)
        assert _air_volume_of_the_accis(building) == before and own() == []
    # Every EMS internal variable that a program of the model reads is in the model
    internals = {str(variable.Name).upper()
                 for variable in building.idfobjects['EnergyManagementSystem:InternalVariable']}
    for program in building.idfobjects['EnergyManagementSystem:Program']:
        for line in (str(value).strip() for value in program.fieldvalues[2:]):
            if '= ZAV_' in line or '= mm_air_volume_' in line:
                assert line.split('=')[1].strip().upper() in internals, line


@needs_energyplus
def test_the_mixed_mode_on_a_model_of_the_accis_in_energyplus(tmp_path):
    # Two days of May of a model of the ACCIS (vrf_ac) with the setpoints of the aPMV in mixed mode, with the
    # changeover in one of its two zones: EnergyPlus runs it (it stopped), the windows open, and check 2 of
    # verify_accim_simulation finds no mismatch
    from accim.sim import apmv
    from accim.sim.accis import add_accis_to_idf
    from accim.utils.verification import verify_accim_simulation

    from .test_pmv_index import _energyplus_with_api

    building = _model(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(building, script_type='vrf_ac', **ACCIS)
        apmv.apply_apmv_setpoints(building, mixed_mode=True, changeover_temp_diff={'Block1:Zone1': 2}, **SETPOINTS)
    results, model = _simulate(tmp_path, building, (5, 20), (5, 21))
    assert (_column(results, 'Window Opening Factor_Block1_Zone1') > 0).sum() > 5
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        found = verify_accim_simulation(str(tmp_path / 'ems' / 'run.eso'), str(model),
                                        eplus_install_dir=str(_energyplus_with_api('25.1')))
    assert found.empty and found.attrs['compared']


@needs_energyplus
def test_the_setpoints_on_a_model_of_the_accis_with_setpoint_temperatures_in_energyplus(tmp_path):
    # A model of the ACCIS with setpoint_type='temperature': its thermostats have operative temperature controls,
    # which stayed without the thermostats that these setpoints replace, and its People objects have no Fanger model
    # (EnergyPlus stopped for each reason; the third review of 2026-12-24, in code that was there). The setpoints
    # alone, two days of May: EnergyPlus runs it, and the Fanger thermostats control its zones
    from accim.sim import apmv
    from accim.sim.accis import add_accis_to_idf

    building = _model(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(building, script_type='vrf_ac', **dict(ACCIS, setpoint_type='temperature'))
        assert len(building.idfobjects['ZoneControl:Thermostat:OperativeTemperature']) == 2
        apmv.apply_apmv_setpoints(building, **SETPOINTS)
    assert len(building.idfobjects['ZoneControl:Thermostat']) == 0
    assert len(building.idfobjects['ZoneControl:Thermostat:OperativeTemperature']) == 0
    assert len(building.idfobjects['ZoneControl:Thermostat:ThermalComfort']) == 2
    results, _ = _simulate(tmp_path, building, (5, 20), (5, 21))
    index = _column(results, 'aPMV_Block1_Zone1')
    assert np.isfinite(index).all() and index.max() > 0.3
    cooling = [column for column in results.columns if 'Cooling Coil Total Cooling Rate' in column]
    assert results[cooling].to_numpy().sum() > 0
    # The cooling setpoint of the zone is that of the PMV in the occupied timesteps, not a setpoint temperature of
    # the ACCIS (which stays in its schedules): no two occupied days have the same one
    setpoint = [column for column in results.columns
                if 'Zone Thermostat Cooling Setpoint Temperature' in column and 'ZONE1' in column.upper()]
    assert len(setpoint) == 1 and results[setpoint[0]].round(2).nunique() > 20


def test_the_accis_with_setpoint_temperatures_refuses_a_model_that_has_the_setpoints(tmp_path):
    # The other order: the setpoints based on the PMV first, and the ACCIS afterwards. With setpoint_type='temperature'
    # the ACCIS took the Fanger model from the People objects, whose PMV the programs of the setpoints read, and left
    # their Fanger thermostats in control: EnergyPlus stopped, without a word of accim (found on 2026-12-25)
    from accim.sim import apmv
    from accim.sim.accis import add_accis_to_idf

    building = _model(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.add_vrf_system(building, verbose=False)
        apmv.apply_apmv_setpoints(building, **SETPOINTS)
    before = building.idfstr()
    for script_type in ('vrf_ac', 'vrf_mm'):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            with pytest.raises(ValueError, match=r"The model has the setpoints based on the PMV of accim.sim.apmv "
                                                 r"\(the EMS programs \['apply_aPMV_Block1_Zone2', "
                                                 r"'apply_aPMV_Block1_Zone1'\]\), whose thermal comfort"):
                add_accis_to_idf(building, script_type=script_type, **dict(ACCIS, setpoint_type='temperature'))
        assert building.idfstr() == before
    # With setpoint_type='pmv' the ACCIS keeps the Fanger model, and the thermostats, which are those of the VRF
    # systems of accim, keep the schedules of the setpoints, which the EMS programs actuate
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(building, script_type='vrf_ac', **ACCIS)
    schedules = sorted((str(setpoint.Fanger_Thermal_Comfort_Heating_Schedule_Name),
                        str(setpoint.Fanger_Thermal_Comfort_Cooling_Schedule_Name))
                       for setpoint in building.idfobjects['ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint'])
    assert schedules == [('PMV_H_SP_Block1:Zone1', 'PMV_C_SP_Block1:Zone1'),
                         ('PMV_H_SP_Block1:Zone2', 'PMV_C_SP_Block1:Zone2')]
    assert len(building.idfobjects['ZoneControl:Thermostat:ThermalComfort']) == 2
    for people in building.idfobjects['People']:
        assert 'Fanger' in [str(getattr(people, f'Thermal_Comfort_Model_{n}_Type')) for n in range(1, 4)]


def test_the_vrf_systems_refuse_a_model_that_got_the_setpoints_without_them(tmp_path):
    # The setpoints on a model without the VRF systems of accim give its zones thermal comfort thermostats of their
    # own, and the VRF systems (those of the ACCIS with setpoint_type='pmv', and add_vrf_system) gave each zone a
    # second one, '<zone> Comfort Control': EnergyPlus stops with two in a zone ("field previously assigned"; the
    # fourth review of 2026-12-25, in code that was there)
    from accim.sim import apmv
    from accim.sim.accis import add_accis_to_idf

    building = _model(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.apply_apmv_setpoints(building, **SETPOINTS)
    thermostats = [str(thermostat.Name) for thermostat in building.idfobjects['ZoneControl:Thermostat:ThermalComfort']]
    assert len(thermostats) == 2 and not any(name.endswith('Comfort Control') for name in thermostats)
    before = building.idfstr()
    message = (r"with thermal comfort thermostats that are not those of the VRF systems of accim \(\['"
               + thermostats[0].replace('(', r'\(').replace(')', r'\)'))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        with pytest.raises(ValueError, match=message):
            add_accis_to_idf(building, script_type='vrf_ac', **ACCIS)
        assert building.idfstr() == before
        with pytest.raises(ValueError, match=message):
            apmv.add_vrf_system(building, verbose=False)
        assert building.idfstr() == before
        with pytest.raises(ValueError, match='whose thermal comfort'):
            add_accis_to_idf(building, script_type='vrf_ac', **dict(ACCIS, setpoint_type='temperature'))
    assert building.idfstr() == before


def _values(building):
    """The values of all the objects of a model (its text, idfstr(), takes eppy much longer)."""
    return {key: [list(obj.fieldvalues) for obj in objects] for key, objects in building.idfobjects.items() if objects}


def test_the_accis_in_mixed_mode_refuses_the_mixed_mode_of_the_setpoints(tmp_path):
    # The mixed mode of the setpoints on a model with the ACCIS in mixed mode is an error; in the other order, until
    # 2026-12-26, both programs gave the opening of the windows, and the last one won, with a warning
    from accim.sim import apmv
    from accim.sim.accis import add_accis_to_idf

    building = _model(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.add_vrf_system(building, verbose=False)
        apmv.apply_apmv_setpoints(building, mixed_mode=True, **SETPOINTS)
        before = _values(building)
        with pytest.raises(ValueError, match=r"The model has the mixed mode of the setpoints based on the PMV of "
                                             r"accim.sim.apmv \(the EMS programs \['apply_mixed_mode_Block1_Zone2', "
                                             r"'apply_mixed_mode_Block1_Zone1'\]\), which opens and closes its "
                                             r"windows: the ACCIS in mixed mode \(script_type='vrf_mm'\)"):
            add_accis_to_idf(building, script_type='vrf_mm', **ACCIS)
        assert _values(building) == before
        # In full air-conditioning the ACCIS leaves the windows as they are, to that mixed mode
        programs = {str(program.Name): list(program.fieldvalues)
                    for program in building.idfobjects['EnergyManagementSystem:Program']}
        add_accis_to_idf(building, script_type='vrf_ac', **ACCIS)
    after = {str(program.Name): list(program.fieldvalues)
             for program in building.idfobjects['EnergyManagementSystem:Program']}
    assert 'RunACCIS_Block1_Zone1' in after and 'RunACCIS_Block1_Zone1' not in programs
    assert {name: after[name] for name in programs} == programs
    opening = [str(actuator.Name) for actuator in building.idfobjects['EnergyManagementSystem:Actuator']
               if str(actuator.Actuated_Component_Control_Type) == 'Venting Opening Factor']
    assert opening and not any(name.endswith('_VentOpenFact') for name in opening)


def test_the_warning_of_the_output_that_the_accis_has_says_why(tmp_path):
    # The zones of the ACCIS have the output 'Occupied Hours_<zone>': EnergyPlus, and eppy, do not tell it apart from
    # the 'Occupied hours_<zone>' of the setpoints
    from accim.sim import apmv
    from accim.sim.accis import add_accis_to_idf

    building = _model(tmp_path)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        add_accis_to_idf(building, script_type='vrf_ac', **ACCIS)
        caught.clear()
        apmv.apply_apmv_setpoints(building, **SETPOINTS)
        messages = [str(warning.message) for warning in caught if 'EMS Output Variable' in str(warning.message)]
        caught.clear()
        apmv.apply_apmv_setpoints(building, **SETPOINTS)
        again = [str(warning.message) for warning in caught if 'EMS Output Variable' in str(warning.message)]
    assert messages == [
        f"EMS Output Variable 'Occupied hours_{zone}' already exists, as 'Occupied Hours_{zone}' (EnergyPlus does not "
        f"tell the upper and lower case apart), with the EMS variable OccHours_{zone}, which counts the occupied hours "
        f"of the zone too, in the ACCIS: the values are the same. Skipping."
        for zone in ('Block1_Zone2', 'Block1_Zone1')]
    # Those of the setpoints themselves, in a second call, as always
    assert "EMS Output Variable 'aPMV_Block1_Zone1' already exists. Skipping." in again


def test_what_the_gate_of_the_accis_takes_for_the_setpoints(tmp_path):
    from accim.sim import apmv
    from accim.sim.build import check_pmv_setpoints

    # A model without the setpoints, and one with an EMS program of the user whose name begins as theirs
    building = _model(tmp_path)
    building.newidfobject('EnergyManagementSystem:Program', Name='Apply_PMV_fan_reset', Program_Line_1='set x = 1')
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        for script_type in ('vrf_ac', 'vrf_mm', 'ex_ac', 'ex_mm'):
            for setpoint_type in ('temperature', 'pmv'):
                check_pmv_setpoints(building, script_type, setpoint_type)
    # A model with thermal comfort thermostats and without the setpoints (that of add_vrf_system) is taken too: the
    # VRF systems replace them, and say so (test_the_vrf_systems_replace_the_thermal_comfort_thermostats_of_the_model)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.add_vrf_system(building, verbose=False)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        for script_type, setpoint_type in (('vrf_mm', 'temperature'), ('vrf_ac', 'pmv'), ('ex_ac', 'temperature')):
            check_pmv_setpoints(building, script_type, setpoint_type)


def _comfort_model(folder, own=True):
    """The sample model with the VRF systems of accim and their thermal comfort thermostats, with other names with
    ``own``: as a model with thermal comfort thermostats that are not those of accim."""
    from accim.sim import apmv

    folder.mkdir()
    building = _model(folder)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.add_vrf_system(building, verbose=False)
    if own:
        for thermostat in building.idfobjects[THERMAL_COMFORT]:
            thermostat.Name = f'PMV of {thermostat.Zone_or_ZoneList_Name}'
    return building


@pytest.mark.parametrize('own', [True, False])
@pytest.mark.parametrize('setpoint_type', ['temperature', 'pmv', None])
def test_the_vrf_systems_replace_the_thermal_comfort_thermostats_of_the_model(tmp_path, setpoint_type, own):
    from accim.sim import apmv
    from accim.sim.accis import add_accis_to_idf

    building = _comfort_model(tmp_path / 'model', own)
    names = [str(thermostat.Name) for thermostat in building.idfobjects[THERMAL_COMFORT]]
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        if setpoint_type is None:
            apmv.add_vrf_system(building, verbose=False)
        else:
            add_accis_to_idf(building, script_type='vrf_ac', **dict(ACCIS, setpoint_type=setpoint_type))
    left = [str(thermostat.Name) for thermostat in building.idfobjects[THERMAL_COMFORT]]
    messages = [str(warning.message) for warning in caught if 'thermal comfort thermostats' in str(warning.message)]
    if setpoint_type == 'temperature':
        # They would control the zones instead of the setpoint temperatures, also those of the VRF systems themselves
        assert left == []
        [message] = messages
        assert message == (f'The thermal comfort thermostats {names} of the model TestModel.idf have been removed: '
                           f'EnergyPlus would control their zones with their thermal comfort setpoints instead of the '
                           f'setpoint temperatures of the ACCIS.')
    else:
        # Those of the VRF systems, one in each zone
        assert left == ['Block1:Zone2 Comfort Control', 'Block1:Zone1 Comfort Control']
        assert len(messages) == own
        assert not own or messages[0] == (
            f'The thermal comfort thermostats {names} of the model TestModel.idf have been removed: the VRF systems of '
            f'accim give the zones their own, and EnergyPlus would stop with two in a zone.')


@needs_energyplus
def test_energyplus_follows_the_setpoint_temperatures_in_a_model_that_had_thermal_comfort_thermostats(tmp_path):
    # Two days of July in Seville. Until 2026-12-26 those thermostats stayed, and controlled the zones: in 253 and 247
    # of the 288 timesteps they were cooled more than 0.5 K below the cooling setpoint of the ACCIS
    from accim.sim.accis import add_accis_to_idf

    results = {}
    for case in ('without', 'with'):
        if case == 'with':
            building = _comfort_model(tmp_path / 'with')
        else:
            (tmp_path / 'without').mkdir()
            building = _model(tmp_path / 'without')
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            add_accis_to_idf(building, script_type='vrf_ac', **dict(ACCIS, setpoint_type='temperature'))
        building.newidfobject('Output:Variable', Key_Value='*', Variable_Name='Zone Mean Air Temperature',
                              Reporting_Frequency='Timestep')
        results[case], _ = _simulate(tmp_path / case / 'run', building, (7, 2), (7, 3))
    for zone in ('BLOCK1:ZONE1', 'BLOCK1:ZONE2'):
        for variable in ('Zone Mean Air Temperature', 'Cooling Coil Total Cooling Rate'):
            columns = [_column(results[case], zone, variable) for case in ('without', 'with')]
            assert np.allclose(*columns, rtol=1e-6, atol=1e-6)
        assert columns[0].max() > 0


def test_addaccis_leaves_out_the_models_of_a_folder_that_have_the_setpoints(tmp_path, monkeypatch):
    # The interface writes the model with the setpoints beside the input IDF, and AddAccis takes all the IDFs of the
    # folder: the one that it cannot take is left out with a warning that names it, and the others get their output
    # IDFs (the fourth review of 2026-12-25)
    from accim.sim import apmv
    from accim.sim.accis import AddAccis

    building = _model(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.add_vrf_system(building, verbose=False)
        apmv.apply_apmv_setpoints(building, **SETPOINTS)
    building.saveas(str(tmp_path / 'TestModel_aPMV.idf'))
    monkeypatch.chdir(tmp_path)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        AddAccis(script_type='vrf_ac', supply_air_temp_input_method='temperature difference', output_type='standard',
                 output_frequencies=['hourly'], keep_existing_outputs=False, energyplus_version='auto',
                 setpoint_type='temperature', comfort_standard=[1], category=[2], comfort_mode=[3], confirm=True,
                 verbose=False)
    messages = [str(warning.message) for warning in caught]
    assert len([m for m in messages if m.startswith('TestModel_aPMV: The model has the setpoints based on the PMV')
                and m.endswith('No output IDFs are generated from it.')]) == 1
    assert len(list(tmp_path.glob('TestModel[[]*.idf'))) == 1
    assert list(tmp_path.glob('TestModel_aPMV[[]*.idf')) == []


@needs_energyplus
def test_the_setpoints_on_a_model_of_the_accis_give_the_results_of_those_after_add_vrf_system(tmp_path):
    # Three days of July, and the days around the beginning of the cooling season of these setpoints (1 June), which
    # is not that of the ACCIS: the same VRF systems, the same thermostats and the same programs of the setpoints
    from accim.sim import apmv
    from accim.sim.accis import add_accis_to_idf

    def results(folder, accis, begin, end):
        folder.mkdir(parents=True)
        building = _model(folder)
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            if accis:
                add_accis_to_idf(building, script_type='vrf_ac', **ACCIS)
            else:
                apmv.add_vrf_system(building, supply_air_temp_input_method='temperature difference', verbose=False)
            apmv.apply_apmv_setpoints(building, adaptive_coefficient_cooling=0.293,
                                      adaptive_coefficient_heating=-0.293, **SETPOINTS)
        building.newidfobject('Output:Variable', Key_Value='*', Variable_Name='Zone Operative Temperature',
                              Reporting_Frequency='Timestep')
        building.newidfobject('Output:Meter', Key_Name='Electricity:HVAC', Reporting_Frequency='Timestep')
        return _simulate(folder, building, begin, end)[0]

    for number, (begin, end) in enumerate((((7, 10), (7, 12)), ((5, 30), (6, 2)))):
        both = results(tmp_path / f'accis_{number}', True, begin, end)
        plain = results(tmp_path / f'vrf_{number}', False, begin, end)
        compared = 0
        for fragments in (('aPMV_Block1_Zone1',), ('aPMV_Block1_Zone2',), ('aPMV Cooling Setpoint_Block1_Zone1',),
                          ('aPMV Heating Setpoint_Block1_Zone2',), ('PMV_C_SP_BLOCK1:ZONE1', 'Schedule Value'),
                          ('BLOCK1:ZONE1', 'Zone Operative Temperature'),
                          ('BLOCK1:ZONE2', 'Zone Operative Temperature'), ('Electricity:HVAC',),
                          ('BLOCK1:ZONE1 VRF INDOOR UNIT DX COOLING COIL', 'Cooling Coil Total Cooling Rate'),
                          ('BLOCK1:ZONE2', 'Zone Thermostat Cooling Setpoint Temperature')):
            found, expected = _column(both, *fragments).to_numpy(), _column(plain, *fragments).to_numpy()
            assert np.array_equal(found, expected), fragments
            compared += 1
        assert compared == 10 and len(both) == len(plain) > 400
        # The coils work in those days: the comparison is not of zones without load
        cooling = _column(both, 'BLOCK1:ZONE1 VRF INDOOR UNIT DX COOLING COIL', 'Cooling Coil Total Cooling Rate')
        assert (cooling > 0).any()
    # ... and in the second run the cooling setpoint is that of each season of the setpoints: 0.2 until 31 May
    # (0.4 with a tolerance of -0.2) and 0.3 from 1 June (-0.1), whatever the season of the ACCIS is
    setpoint = _column(both, 'aPMV Cooling Setpoint_Block1_Zone1').to_numpy()
    occupied = setpoint < 50
    assert np.allclose(sorted(set(np.round(setpoint[occupied], 6))), [0.2, 0.3])
    assert np.allclose(setpoint[:288][occupied[:288]], 0.2) and np.allclose(setpoint[288:][occupied[288:]], 0.3)
