"""Tests of ``accim.sim.hvac.comfort_averages``: the thermal comfort thermostats of the zones with several groups of
occupants follow one of them, since EnergyPlus 22.2 to 26.2 calculates the average of all of those zones but the first
wrongly (it does not reset the number of occupants from one zone to the next)."""
import shutil
import subprocess
import warnings
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from accim.energyplus import find_energyplus
from accim.sim import apmv
from accim.sim.accis import load_idf, units_from_table
from accim.sim.hvac.comfort_averages import _floor_areas, follow_one_group

from .test_pmv_index import SAMPLE_EPW, SAMPLE_IDF, _model

COMFORT = 'ZoneControl:Thermostat:ThermalComfort'
ZONES = ('Block1:Zone1', 'Block1:Zone2')


def _groups(building, zones=ZONES, occupants=(2, 5), name='More'):
    """Give the People object of some zones a number of occupants, and add another one to them with another number."""
    for people in list(building.idfobjects['People']):
        if people.Zone_or_ZoneList_or_Space_or_SpaceList_Name in zones:
            people.Number_of_People_Calculation_Method = 'People'
            people.Number_of_People = occupants[0]
            copy = building.copyidfobject(people)
            copy.Name = f'{name} {people.Name}'
            copy.Number_of_People = occupants[1]


def _follow(building):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        followed = follow_one_group(building)
    return followed, [str(warning.message) for warning in caught]


def _thermostats(building):
    return {str(t.Zone_or_ZoneList_Name): (t.Averaging_Method, t.Specific_People_Name)
            for t in building.idfobjects[COMFORT]}


def test_the_thermostats_follow_the_group_with_the_most_occupants(tmp_path):
    building = _model(tmp_path)
    _groups(building)
    with pytest.warns(UserWarning, match='calculates that average wrongly') as caught:
        apmv.add_vrf_system(building, verbose=False)
    followed = {zone: f'More People {zone}' for zone in ZONES}
    assert _thermostats(building) == {zone: ('SpecificObject', name) for zone, name in followed.items()}
    [message] = [str(w.message) for w in caught if 'wrongly' in str(w.message)]
    assert 'EnergyPlus 25.1' in message and all(name in message for name in followed.values())
    # The setpoints of the PMV keep them, without another warning
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        apmv.apply_pmv_setpoints(building, verbose=False)
    assert not [w for w in caught if 'wrongly' in str(w.message)]
    assert {method for method, _ in _thermostats(building).values()} == {'SpecificObject'}


def test_the_setpoints_give_them_to_the_thermostats_that_they_add(tmp_path):
    # In a model with its own HVAC systems, by the occupants per floor area too (that of the zone)
    from .golden_master import runner

    if find_energyplus('25.1', required=False) is None:
        pytest.skip('needs EnergyPlus 25.1 (its IDD)')
    building = load_idf(runner.copy_input_model('exptac', tmp_path))
    _groups(building, occupants=(3, 0))
    for people in building.idfobjects['People']:
        if people.Name.startswith('More'):
            people.Number_of_People_Calculation_Method = 'People/Area'
            people.People_per_Floor_Area = 1.0
    with pytest.warns(UserWarning, match='calculates that average wrongly'):
        apmv.apply_pmv_setpoints(building, verbose=False)
    assert _thermostats(building) == {zone: ('SpecificObject', f'More People {zone}') for zone in ZONES}


def test_the_models_that_do_not_need_it_do_not_change(tmp_path):
    # One zone with several groups: EnergyPlus calculates the average of the first one right
    building = _model(tmp_path)
    _groups(building, zones=ZONES[:1])
    apmv.add_vrf_system(building, verbose=False)
    assert _follow(building) == ({}, [])
    assert set(_thermostats(building).values()) == {('PeopleAverage', '')}
    # A thermostat that follows a group already
    _groups(building, zones=ZONES[1:])
    [chosen] = [t for t in building.idfobjects[COMFORT] if t.Zone_or_ZoneList_Name == ZONES[0]]
    chosen.Averaging_Method, chosen.Specific_People_Name = 'SpecificObject', f'People {ZONES[0]}'
    assert _follow(building) == ({}, [])
    # EnergyPlus 22.1 and those before reset the number of occupants
    chosen.Averaging_Method = 'ObjectAverage'
    assert follow_one_group(SimpleNamespace(idd_version=(22, 1, 0))) == {}
    followed, [message] = _follow(building)
    assert followed == {zone: f'More People {zone}' for zone in ZONES}


def _floor(building, zone, length, space=''):
    building.newidfobject('Floor:GroundContact', Name=f'Floor {zone} {space}', Zone_Name=zone, Space_Name=space,
                          Construction_Name=building.idfobjects['Construction'][0].Name, Azimuth_Angle=0, Tilt_Angle=180,
                          Length=length, Width=5)


def test_the_floor_areas_are_those_of_energyplus(tmp_path):
    # As EnergyPlus 25.1 and 26.2 report them (the 'Zone Information' of the .eio), for the occupants per floor area:
    # until the review of 2026-12-26 those of other objects than BuildingSurface:Detailed were 0
    building = _model(tmp_path)
    fields = {str(zone.Name).upper(): float(zone.Floor_Area) for zone in building.idfobjects['Zone']}
    assert set(fields) == {zone.upper() for zone in ZONES}
    # The field of the zone, whatever its floors are, with a single space
    assert _floor_areas(building) == (fields, fields)
    for zone in building.idfobjects['Zone']:
        zone.Floor_Area = 'autocalculate'
    floors = {}
    for surface in list(building.idfobjects['BuildingSurface:Detailed']):
        if surface.Surface_Type.upper() == 'FLOOR':
            floors[surface.Zone_Name.upper()] = floors.get(surface.Zone_Name.upper(), 0) + surface.area
    assert _floor_areas(building)[0] == pytest.approx(floors)
    # Other floors, and two spaces: the floors without a space are those of the last one, '<zone>-Remainder'
    building.newidfobject('Space', Name='Store', Zone_Name=ZONES[0])
    _floor(building, ZONES[0], 2, 'Store')
    _floor(building, ZONES[0], 4)
    first, second = (zone.upper() for zone in ZONES)
    zones, spaces = _floor_areas(building)
    assert zones == pytest.approx({first: floors[first] + 30, second: floors[second]})
    assert spaces == pytest.approx({'STORE': 10, f'{first}-REMAINDER': floors[first] + 20, second: floors[second]})
    # The field of a space is its area; the zone with its own field shares it out in proportion
    building.idfobjects['Space'][0].Floor_Area = 40
    zones, spaces = _floor_areas(building)
    assert zones[first] == pytest.approx(floors[first] + 60) and spaces['STORE'] == 40
    building.idfobjects['Zone'][[z.Name for z in building.idfobjects['Zone']].index(ZONES[0])].Floor_Area = 8
    zones, shared = _floor_areas(building)
    assert zones[first] == 8 and shared['STORE'] == pytest.approx(8 * 40 / (floors[first] + 60))


def test_the_group_of_the_occupants_per_floor_area_with_another_type_of_floor(tmp_path):
    building = _model(tmp_path)
    for zone in building.idfobjects['Zone']:
        zone.Floor_Area = 'autocalculate'
    for surface in list(building.idfobjects['BuildingSurface:Detailed']):
        if surface.Surface_Type.upper() == 'FLOOR':
            building.removeidfobject(surface)
    for zone in ZONES:
        _floor(building, zone, 8)
    _groups(building, occupants=(2, 0))
    for people in building.idfobjects['People']:
        if people.Name.startswith('More'):
            # 20 people in 40 m2, against 2
            people.Number_of_People_Calculation_Method, people.People_per_Floor_Area = 'People/Area', 0.5
    with pytest.warns(UserWarning, match='calculates that average wrongly'):
        apmv.add_vrf_system(building, verbose=False)
    assert _thermostats(building) == {zone: ('SpecificObject', f'More People {zone}') for zone in ZONES}


def test_the_thermostats_of_a_list_of_zones_get_a_warning(tmp_path):
    building = _model(tmp_path)
    apmv.add_vrf_system(building, verbose=False)
    _groups(building)
    first, second = building.idfobjects[COMFORT]
    building.newidfobject('ZoneList', Name='Both', Zone_1_Name=ZONES[0], Zone_2_Name=ZONES[1])
    first.Zone_or_ZoneList_Name = 'BOTH'
    building.removeidfobject(second)
    followed, [message] = _follow(building)
    assert followed == {} and _thermostats(building) == {'BOTH': ('PeopleAverage', '')}
    assert message.endswith('Give each zone a thermostat of its own.') and str(first.Name) in message


@pytest.mark.skipif(find_energyplus('25.1', required=False) is None or not SAMPLE_EPW.exists(),
                    reason='needs EnergyPlus 25.1 and the sample files of the repository')
def test_energyplus_gives_two_groups_the_setpoints_of_one(tmp_path):
    """A July day in Seville of the sample model with the occupants of each zone in one People object, and in two with
    half of them each: the same temperatures and setpoint temperatures (EnergyPlus stopped with the second one until
    2026-12-26, "Effective heating set-point higher than effective cooling set-point")."""
    energyplus = find_energyplus('25.1') / 'energyplus.exe'
    results = {}
    for case, occupants in {'one': (4,), 'two': (2, 2)}.items():
        folder = tmp_path / case
        folder.mkdir()
        shutil.copy(SAMPLE_IDF, folder / 'source.idf')
        building = load_idf(folder / 'source.idf')
        with units_from_table(), warnings.catch_warnings():
            warnings.simplefilter('ignore', UserWarning)
            if case == 'two':
                _groups(building, occupants=occupants)
            else:
                for people in building.idfobjects['People']:
                    people.Number_of_People_Calculation_Method, people.Number_of_People = 'People', occupants[0]
            apmv.add_vrf_system(building, verbose=False)
            apmv.set_pmv_input_parameters(building, 110, 0.5, 0.1, 0, verbose=False)
            apmv.apply_pmv_setpoints(building, verbose=False)
            [period] = building.idfobjects['RunPeriod']
            period.Begin_Month = period.End_Month = 7
            period.Begin_Day_of_Month = period.End_Day_of_Month = 8
            building.idfobjects['SimulationControl'][0].Run_Simulation_for_Sizing_Periods = 'No'
            building.removeallidfobjects('Output:Variable')
            for variable in ('Zone Thermostat Cooling Setpoint Temperature', 'Zone Mean Air Temperature'):
                building.newidfobject('Output:Variable', Key_Value='*', Variable_Name=variable,
                                      Reporting_Frequency='Timestep')
            building.saveas(str(folder / 'model.idf'))
        result = subprocess.run([str(energyplus), '-d', str(folder / 'out'), '-r', '-w', str(SAMPLE_EPW),
                                 str(folder / 'model.idf')], capture_output=True, text=True)
        assert result.returncode == 0, result.stdout[-3000:]
        table = pd.read_csv(folder / 'out' / 'eplusout.csv')
        results[case] = table[[c for c in table.columns if 'Setpoint Temperature' in c or 'Mean Air' in c]]
    assert results['one'].shape[1] == 4 and list(results['one'].columns) == list(results['two'].columns)
    assert np.allclose(results['one'], results['two'], atol=0.02)
