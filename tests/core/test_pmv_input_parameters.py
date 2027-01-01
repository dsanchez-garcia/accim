"""Tests for accim.sim.apmv.set_pmv_input_parameters with the values by season of the activity level and the clothing
insulation, and the dynamic clothing model of ASHRAE 55 (proposal A5 after accim 1.1.0), and for
accim.sim.people.set_clothing_method, the method of the clothing insulation of the People objects.

Since the parameters of the schedules of the People objects of the parametric module (accim 1.2.0), the air velocity
takes values by season too, a dictionary with one season keeps the value of the other season of the schedule of the
People object, and the Fanger model goes beside the thermal comfort models that the People objects have.

A dictionary {'heating_season': x, 'cooling_season': y} gives a Schedule:Compact with the value of the cooling season
from cooling_season_start to the day before cooling_season_end, as the EMS program set_cooling_season of the PMV-based
setpoints, and that of the heating season the rest of the year; 'dynamic_ashrae55' sets the Clothing Insulation
Calculation Method DynamicClothingModelASHRAE55 of the People objects. The ``schedule`` of set_clothing_method is the
clothing insulation schedule, and ``calculation_method_schedule`` that of the method CalculationMethodSchedule (the
choice of the author). The tests that simulate run the sample model with EnergyPlus 25.1. The People:Instance objects
of EnergyPlus 26.2 are tested in test_people_instance.py and test_energyplus_versions.py.

The clothing insulation can also be a function of an outdoor temperature of the weather file (task H6 of the review of
accim 1.2.0): its hourly values are a Schedule:File object, which EnergyPlus 25.1 reads hour by hour.
"""
import shutil
import subprocess
import warnings
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from accim.energyplus import find_energyplus
from accim.sim import apmv
from accim.sim.accis import load_idf
from accim.sim.people import set_clothing_method
from accim.sim.pmv_index import metabolic_correction_names

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
# One People object for the two floors (a SpaceList)
RESIDENTIAL_IDF = (REPO / 'accim' / 'sample_files' / 'jupyter_notebooks' / 'example_apmv_setpoints_paper'
                   / 'TestModel_TestResidentialUnit.idf')
SAMPLE_EPW = (REPO / 'accim' / 'sample_files' / 'jupyter_notebooks' / 'parametric_and_optimisation_examples'
              / 'Seville.epw')
ZONES = ('Block1:Zone1', 'Block1:Zone2')
# The clothing insulation of the heating and cooling seasons of the design criteria of EN 16798-1 and ISO 7730
CLOTHING = {'heating_season': 1.0, 'cooling_season': 0.5}
ACTIVITY = {'heating_season': 120, 'cooling_season': 100}
AIR_VELOCITY = {'heating_season': 0.1, 'cooling_season': 0.3}


def _model(tmp_path, source=SAMPLE_IDF):
    """A model of EnergyPlus 25.1, read by eppy."""
    if find_energyplus('25.1', required=False) is None or not source.exists():
        pytest.skip('needs EnergyPlus 25.1 (its IDD) and the sample IDFs of the repository')
    path = tmp_path / source.name
    shutil.copy(source, path)
    return load_idf(path)


def _people(building, zone):
    """The People object of a zone of the sample model, and the name of its schedules."""
    return building.getobject('People', f'People {zone}'), f'People_{zone.replace(":", "_")}'


def _fields(building, name):
    """The fields of a Schedule:Compact object after its type limits."""
    return [str(field) for field in building.getobject('Schedule:Compact', name).fieldvalues[3:] if str(field)]


def _periods(*periods):
    """The fields of a Schedule:Compact object with a value until each date."""
    return [field for (through, value) in periods
            for field in (f'Through: {through}', 'For: AllDays', f'Until: 24:00,{value}')]


def _value(building, name, day_of_year):
    """The value of a Schedule:Compact object of set_pmv_input_parameters on a day of a year that is not a leap year."""
    day = date(2007, 1, 1) + timedelta(days=day_of_year - 1)
    fields = _fields(building, name)
    for through, days, until in zip(fields[0::3], fields[1::3], fields[2::3]):
        assert days == 'For: AllDays' and until.startswith('Until: 24:00,')
        month, day_of_month = (int(n) for n in through.replace('Through:', '').split('/'))
        if (day.month, day.day) <= (month, day_of_month):
            return float(until.split(',')[1])
    raise AssertionError(f'{name} has no value for the day {day_of_year}')


def test_the_clothing_insulation_and_the_activity_level_by_season(tmp_path):
    building = _model(tmp_path)
    apmv.set_pmv_input_parameters(building, clothing_insulation=CLOTHING, activity_level=ACTIVITY, verbose=False)

    for zone in ZONES:
        people, name = _people(building, zone)
        assert people.Clothing_Insulation_Schedule_Name == f'Sch_Clo_{name}'
        assert people.Activity_Level_Schedule_Name == f'Sch_Act_{name}'
        assert people.Clothing_Insulation_Calculation_Method == 'ClothingInsulationSchedule'
        assert people.Thermal_Comfort_Model_1_Type == 'Fanger'
        # The cooling season of the setpoints by default: from the day 121 (1 May) to the day 273 (30 September)
        assert _fields(building, f'Sch_Clo_{name}') == _periods(('4/30', 1.0), ('9/30', 0.5), ('12/31', 1.0))
        days = (120, 121, 273, 274, 275)
        assert [_value(building, f'Sch_Clo_{name}', day) for day in days] == [1.0, 0.5, 0.5, 1.0, 1.0]
        assert [_value(building, f'Sch_Act_{name}', day) for day in days] == [120, 100, 100, 120, 120]


@pytest.mark.parametrize('start, end', [('01/11', '01/03'), (305, 60)])
def test_a_cooling_season_that_goes_on_into_the_next_year(tmp_path, start, end):
    building = _model(tmp_path)
    apmv.set_pmv_input_parameters(building, clothing_insulation=CLOTHING, cooling_season_start=start,
                                  cooling_season_end=end, verbose=False)

    name = 'Sch_Clo_People_Block1_Zone1'
    assert _fields(building, name) == _periods(('2/28', 0.5), ('10/31', 1.0), ('12/31', 0.5))
    assert [_value(building, name, day) for day in (1, 59, 60, 304, 305, 365)] == [0.5, 0.5, 1.0, 1.0, 0.5, 0.5]


@pytest.mark.parametrize('start, end, periods', [
    (1, 274, [('9/30', 0.5), ('12/31', 1.0)]),
    (121, 366, [('4/30', 1.0), ('12/31', 0.5)]),
    (305, 1, [('10/31', 1.0), ('12/31', 0.5)]),
])
def test_a_cooling_season_from_the_beginning_or_to_the_end_of_the_year(tmp_path, start, end, periods):
    building = _model(tmp_path)
    apmv.set_pmv_input_parameters(building, clothing_insulation=CLOTHING, cooling_season_start=start,
                                  cooling_season_end=end, verbose=False)

    assert _fields(building, 'Sch_Clo_People_Block1_Zone1') == _periods(*periods)


def test_the_dynamic_clothing_model_of_ashrae_55(tmp_path):
    building = _model(tmp_path)
    apmv.set_pmv_input_parameters(building, clothing_insulation=0.5, verbose=False)
    apmv.set_pmv_input_parameters(building, clothing_insulation='Dynamic_ASHRAE55', verbose=False)

    for zone in ZONES:
        people, name = _people(building, zone)
        assert people.Clothing_Insulation_Calculation_Method == 'DynamicClothingModelASHRAE55'
        assert people.Thermal_Comfort_Model_1_Type == 'Fanger'
        # EnergyPlus does not read the clothing insulation schedule, which does not change
        assert people.Clothing_Insulation_Schedule_Name == f'Sch_Clo_{name}'
        assert _fields(building, f'Sch_Clo_{name}') == _periods(('12/31', 0.5))

    # A number (or a dictionary by season) sets the method of the clothing insulation schedule again
    apmv.set_pmv_input_parameters(building, clothing_insulation=0.7, verbose=False)
    for zone in ZONES:
        people, name = _people(building, zone)
        assert people.Clothing_Insulation_Calculation_Method == 'ClothingInsulationSchedule'
        assert _fields(building, f'Sch_Clo_{name}') == _periods(('12/31', 0.7))


def test_a_new_call_writes_the_new_values(tmp_path):
    # Before accim 1.2.0, a new call kept the schedule of the first one, with its value
    building = _model(tmp_path)
    name = 'Sch_Clo_People_Block1_Zone1'
    for clothing, periods in [(0.5, [('12/31', 0.5)]), (1.0, [('12/31', 1.0)]),
                              (CLOTHING, [('4/30', 1.0), ('9/30', 0.5), ('12/31', 1.0)]), (0.6, [('12/31', 0.6)])]:
        apmv.set_pmv_input_parameters(building, clothing_insulation=clothing, verbose=False)
        assert _fields(building, name) == _periods(*periods)
    assert sorted(s.Name for s in building.idfobjects['Schedule:Compact'] if s.Name.startswith('Sch_Clo_')) == [
        'Sch_Clo_People_Block1_Zone1', 'Sch_Clo_People_Block1_Zone2']


def test_the_values_by_zone(tmp_path):
    building = _model(tmp_path)
    apmv.set_pmv_input_parameters(building, clothing_insulation={'Block1:Zone1': 'dynamic_ashrae55',
                                                                  'Block1:Zone2': CLOTHING},
                                  activity_level={'Block1:Zone1': ACTIVITY, 'Block1:Zone2': 110}, verbose=False)

    zone1, name1 = _people(building, 'Block1:Zone1')
    zone2, name2 = _people(building, 'Block1:Zone2')
    assert zone1.Clothing_Insulation_Calculation_Method == 'DynamicClothingModelASHRAE55'
    assert zone2.Clothing_Insulation_Calculation_Method == 'ClothingInsulationSchedule'
    assert [_value(building, f'Sch_Clo_{name2}', day) for day in (120, 121)] == [1.0, 0.5]
    assert [_value(building, f'Sch_Act_{name1}', day) for day in (120, 121)] == [120, 100]
    assert _fields(building, f'Sch_Act_{name2}') == _periods(('12/31', 110))


def test_the_air_velocity_by_season(tmp_path):
    # As the activity level and the clothing insulation (accim 1.2.0)
    building = _model(tmp_path)
    apmv.set_pmv_input_parameters(building, air_velocity=AIR_VELOCITY, cooling_season_start='01/04',
                                  cooling_season_end='01/11', verbose=False)

    for zone in ZONES:
        people, name = _people(building, zone)
        assert people.Air_Velocity_Schedule_Name == f'Sch_Vel_{name}'
        assert _fields(building, f'Sch_Vel_{name}') == _periods(('3/31', 0.1), ('10/31', 0.3), ('12/31', 0.1))
        assert [_value(building, f'Sch_Vel_{name}', day) for day in (90, 91, 304, 305)] == [0.1, 0.3, 0.3, 0.1]


def test_a_dictionary_with_one_season_keeps_the_value_of_the_other_season(tmp_path):
    building = _model(tmp_path)
    name = 'Sch_Clo_People_Block1_Zone1'
    days = (120, 121, 273, 274)
    apmv.set_pmv_input_parameters(building, clothing_insulation=CLOTHING, verbose=False)
    # The value of the heating season (1.0 clo) is that of the schedule of the People object
    apmv.set_pmv_input_parameters(building, clothing_insulation={'cooling_season': 0.6}, verbose=False)
    assert _fields(building, name) == _periods(('4/30', 1.0), ('9/30', 0.6), ('12/31', 1.0))
    apmv.set_pmv_input_parameters(building, clothing_insulation={'heating_season': 0.9}, verbose=False)
    assert [_value(building, name, day) for day in days] == [0.9, 0.6, 0.6, 0.9]
    assert building.getobject('People', 'People Block1:Zone1').Clothing_Insulation_Schedule_Name == name
    # A schedule with one value for the year has it in both seasons: that of a call with a number...
    apmv.set_pmv_input_parameters(building, air_velocity=0.2, verbose=False)
    apmv.set_pmv_input_parameters(building, air_velocity={'cooling_season': 0.4}, verbose=False)
    assert [_value(building, 'Sch_Vel_People_Block1_Zone1', day) for day in days] == [0.2, 0.4, 0.4, 0.2]
    # ... and that of the model: the activity level schedules of the sample model, with one value
    activity = {zone: float(_fields(building, _people(building, zone)[0].Activity_Level_Schedule_Name)[-1])
                for zone in ZONES}
    apmv.set_pmv_input_parameters(building, activity_level={'heating_season': 125}, verbose=False)
    for zone in ZONES:
        people, people_name = _people(building, zone)
        assert people.Activity_Level_Schedule_Name == f'Sch_Act_{people_name}'
        assert [_value(building, f'Sch_Act_{people_name}', day) for day in days] == [
            125, activity[zone], activity[zone], 125]
    # A cooling season that goes on into the next year, with the same days
    arguments = dict(cooling_season_start='01/11', cooling_season_end='01/03', verbose=False)
    apmv.set_pmv_input_parameters(building, clothing_insulation=CLOTHING, **arguments)
    apmv.set_pmv_input_parameters(building, clothing_insulation={'heating_season': 0.8}, **arguments)
    assert [_value(building, name, day) for day in (1, 59, 60, 304, 305, 365)] == [0.5, 0.5, 0.8, 0.8, 0.5, 0.5]


def test_one_season_of_one_zone(tmp_path):
    building = _model(tmp_path)
    apmv.set_pmv_input_parameters(building, clothing_insulation=CLOTHING, verbose=False)
    apmv.set_pmv_input_parameters(building, clothing_insulation={'Block1:Zone1': {'cooling_season': 0.4}},
                                  verbose=False)
    assert [_value(building, 'Sch_Clo_People_Block1_Zone1', day) for day in (120, 121)] == [1.0, 0.4]
    assert [_value(building, 'Sch_Clo_People_Block1_Zone2', day) for day in (120, 121)] == [1.0, 0.5]


def test_one_season_in_a_model_read_from_its_file(tmp_path):
    # eppy reads the field 'Until: 24:00,0.5' of the schedules of this function as two fields
    building = _model(tmp_path)
    apmv.set_pmv_input_parameters(building, clothing_insulation=CLOTHING, activity_level=115, verbose=False)
    building.saveas(str(tmp_path / 'saved.idf'))
    building = load_idf(tmp_path / 'saved.idf')
    assert len(building.getobject('Schedule:Compact', 'Sch_Clo_People_Block1_Zone1').fieldvalues[3:]) == 12
    apmv.set_pmv_input_parameters(building, clothing_insulation={'cooling_season': 0.6},
                                  activity_level={'cooling_season': 105}, verbose=False)
    for zone in ZONES:
        _, name = _people(building, zone)
        assert [_value(building, f'Sch_Clo_{name}', day) for day in (120, 121, 273, 274)] == [1.0, 0.6, 0.6, 1.0]
        assert [_value(building, f'Sch_Act_{name}', day) for day in (120, 121, 273, 274)] == [115, 105, 105, 115]


def test_one_season_with_a_schedule_of_one_value_written_otherwise(tmp_path):
    # A Schedule:Constant object, and a Schedule:Compact object with other spaces and capitals than those of accim
    building = _model(tmp_path)
    days = (120, 121, 273, 274)
    building.newidfobject('Schedule:Constant', Name='Constant activity', Schedule_Type_Limits_Name='Any Number',
                          Hourly_Value=117)
    building.newidfobject('Schedule:Compact', Name='Still air', Schedule_Type_Limits_Name='Any Number',
                          Field_1='THROUGH:12/31', Field_2='for: alldays', Field_3='Until:  24:00', Field_4=0.15)
    for zone in ZONES:
        people, _ = _people(building, zone)
        people.Activity_Level_Schedule_Name = 'Constant activity'
        people.Air_Velocity_Schedule_Name = 'Still air'
    apmv.set_pmv_input_parameters(building, activity_level={'cooling_season': 100},
                                  air_velocity={'heating_season': 0.1}, verbose=False)
    for zone in ZONES:
        people, people_name = _people(building, zone)
        assert people.Activity_Level_Schedule_Name == f'Sch_Act_{people_name}'
        assert [_value(building, f'Sch_Act_{people_name}', day) for day in days] == [117, 100, 100, 117]
        assert [_value(building, f'Sch_Vel_{people_name}', day) for day in days] == [0.1, 0.15, 0.15, 0.1]
    # The schedules of the model stay, for the other objects that may read them
    assert building.getobject('Schedule:Constant', 'Constant activity').Hourly_Value == 117
    assert building.getobject('Schedule:Compact', 'Still air') is not None


def test_one_season_needs_a_schedule_of_this_function_with_the_same_days(tmp_path):
    building = _model(tmp_path)
    apmv.set_pmv_input_parameters(building, clothing_insulation=CLOTHING, verbose=False)
    before = building.idfstr()
    # With other days of the cooling season, the schedule does not say which of its values is that of each season
    for arguments in (dict(cooling_season_start=100), dict(cooling_season_end=300),
                      dict(cooling_season_start='01/11', cooling_season_end='01/03')):
        with pytest.raises(ValueError, match=r"A dictionary of clothing_insulation with 'cooling_season' only keeps "
                                             r"the value of the other season.*'People Block1:Zone[12]' "
                                             r"\(Sch_Clo_People_Block1_Zone[12]\) is not one that this function "
                                             r"writes.*Give the values of both seasons"):
            apmv.set_pmv_input_parameters(building, clothing_insulation={'cooling_season': 0.6}, verbose=False,
                                          **arguments)
        assert building.idfstr() == before
    # A schedule with other periods: that of the working days of the sample model
    people, _ = _people(building, 'Block1:Zone1')
    people.Air_Velocity_Schedule_Name = people.Number_of_People_Schedule_Name
    before = building.idfstr()
    with pytest.raises(ValueError, match=r"air_velocity with 'heating_season' only keeps.*is not one that this "
                                         r"function writes"):
        apmv.set_pmv_input_parameters(building, air_velocity={'heating_season': 0.2}, verbose=False)
    # And a People object without the schedule
    people.Air_Velocity_Schedule_Name = ''
    with pytest.raises(ValueError, match=r"that of 'People Block1:Zone1' \(none\) is not one that this function "
                                         r"writes"):
        apmv.set_pmv_input_parameters(building, air_velocity={'heating_season': 0.2}, verbose=False)


def test_the_fanger_model_goes_beside_the_models_of_the_people_objects(tmp_path):
    # Before accim 1.2.0 the Fanger model replaced the first model: in a model with the ACCIS, AdaptiveASH55, whose
    # running mean outdoor temperature a sensor of the ACCIS reads, so EnergyPlus stopped with a fatal error
    building = _model(tmp_path)
    zone1, _ = _people(building, 'Block1:Zone1')
    zone2, _ = _people(building, 'Block1:Zone2')
    zone1.Thermal_Comfort_Model_1_Type = 'AdaptiveASH55'
    zone1.Thermal_Comfort_Model_2_Type = 'AdaptiveCEN15251'
    zone2.Thermal_Comfort_Model_1_Type = 'Pierce'
    zone2.Thermal_Comfort_Model_2_Type = 'fanger'
    apmv.set_pmv_input_parameters(building, clothing_insulation=0.7, verbose=False)
    apmv.set_pmv_input_parameters(building, air_velocity=0.2, verbose=False)

    def models(people):
        return [str(getattr(people, f'Thermal_Comfort_Model_{number}_Type')) for number in range(1, 5)]

    # The first empty field of a People object without the Fanger model; nothing for one that has it
    assert models(zone1) == ['AdaptiveASH55', 'AdaptiveCEN15251', 'Fanger', '']
    assert models(zone2) == ['Pierce', 'fanger', '', '']


def _values(building):
    """The values of all the objects of a model (its text, idfstr(), takes eppy much longer)."""
    return {key: [list(obj.fieldvalues) for obj in objects] for key, objects in building.idfobjects.items() if objects}


def test_a_people_object_without_a_field_for_the_fanger_model_is_an_error(tmp_path):
    # Until 2026-12-26 the Fanger model replaced its first model, while the setpoints based on the PMV raised an error
    # with the same object
    building = _model(tmp_path)
    zone1, _ = _people(building, 'Block1:Zone1')
    fields = [f'Thermal_Comfort_Model_{number}_Type' for number in range(1, 8)
              if f'Thermal_Comfort_Model_{number}_Type' in zone1.fieldnames]
    for field in fields:
        zone1[field] = 'Pierce'
    before = _values(building)
    message = 'The PEOPLE object "People Block1:Zone1" has no empty field for the thermal comfort model \'Fanger\''
    with pytest.raises(ValueError, match=message):
        apmv.set_pmv_input_parameters(building, clothing_insulation=0.7, verbose=False)
    assert _values(building) == before
    with pytest.raises(ValueError, match=message):
        apmv.apply_pmv_setpoints(building, verbose=False)
    assert _values(building) == before
    # The other zone can get its schedules, and a People object that has the model already needs no field for it
    apmv.set_pmv_input_parameters(building, clothing_insulation={'Block1:Zone2': 0.7}, verbose=False)
    assert [str(zone1[field]) for field in fields] == ['Pierce'] * len(fields)
    zone1[fields[-1]] = 'Fanger'
    apmv.set_pmv_input_parameters(building, clothing_insulation=0.7, verbose=False)
    assert [str(zone1[field]) for field in fields] == ['Pierce'] * (len(fields) - 1) + ['Fanger']


@pytest.mark.parametrize('arguments, message', [
    (dict(activity_level='dynamic_ashrae55'), 'is a value of clothing_insulation, not of activity_level'),
    (dict(air_velocity='dynamic_ashrae55'), 'is a value of clothing_insulation, not of air_velocity'),
    # A dictionary with one season is valid since accim 1.2.0 (it keeps the value of the other season), but the
    # clothing insulation schedule of the sample model is not one of this function, which could give that value
    (dict(clothing_insulation={'heating_season': 1.0}), 'is not one that this function writes'),
    (dict(clothing_insulation={'Block1:Zone1': {'heating_season': 1.0, 'summer': 0.5}}),
     "must have the keys 'heating_season' and 'cooling_season' only"),
    (dict(air_velocity={'Block1:Zone1': {'summer': 0.5}}),
     "must have the keys 'heating_season' and 'cooling_season' only"),
    (dict(air_velocity={'heating_season': '0.1'}), 'must be numbers'),
    (dict(activity_level={'heating_season': '120', 'cooling_season': 100}), 'must be numbers'),
    (dict(clothing_insulation=CLOTHING, cooling_season_start=0), 'cooling_season_start must be a day of the year'),
    (dict(clothing_insulation=CLOTHING, cooling_season_end='31/02'), 'cooling_season_end must be a day of the year'),
    (dict(clothing_insulation=CLOTHING, cooling_season_start='01/05', cooling_season_end=121),
     'must be different days'),
])
def test_the_wrong_values_stop_before_changing_the_model(tmp_path, arguments, message):
    building = _model(tmp_path)
    before = building.idfstr()

    with pytest.raises(ValueError, match=message):
        apmv.set_pmv_input_parameters(building, verbose=False, **arguments)
    assert building.idfstr() == before


def test_a_people_object_of_several_zones(tmp_path):
    building = _model(tmp_path, RESIDENTIAL_IDF)
    floors = apmv.get_available_target_names(building)
    people = building.idfobjects['People'][0]

    # A People object has one schedule: with different values for its zones, that of the first zone, with a warning
    with pytest.warns(UserWarning, match=f"different values of clothing_insulation.*'{floors[0]}' is used"):
        apmv.set_pmv_input_parameters(building, clothing_insulation={floors[0]: CLOTHING,
                                                                      floors[1]: 'dynamic_ashrae55'}, verbose=False)
    assert people.Clothing_Insulation_Calculation_Method != 'DynamicClothingModelASHRAE55'
    assert [_value(building, people.Clothing_Insulation_Schedule_Name, day) for day in (120, 121)] == [1.0, 0.5]

    # The same values for both zones, without warnings
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        apmv.set_pmv_input_parameters(building, clothing_insulation={floors[0]: CLOTHING, floors[1]: dict(CLOTHING)},
                                      verbose=False)
    assert not [w for w in caught if 'different values' in str(w.message)]


def test_the_metabolic_correction_copies_the_activity_level_by_season(tmp_path):
    building = _model(tmp_path)
    apmv.set_pmv_input_parameters(building, activity_level=ACTIVITY, verbose=False)
    apmv.apply_epmv_setpoints(building, metabolic_correction=True, verbose=False)

    for zone in ZONES:
        people, name = _people(building, zone)
        names = metabolic_correction_names(people.Name)
        assert people.Activity_Level_Schedule_Name == names['schedule']
        # The copy that the EMS sets has the values by season, and the sensor of the activity level without the
        # correction reads the schedule of set_pmv_input_parameters
        assert _fields(building, names['schedule']) == _fields(building, f'Sch_Act_{name}')
        sensor = building.getobject('EnergyManagementSystem:Sensor', names['base'])
        assert sensor.OutputVariable_or_OutputMeter_Index_Key_Name == f'Sch_Act_{name}'


def _energyplus():
    """The executable of EnergyPlus 25.1, or None."""
    folder = find_energyplus('25.1', required=False)
    if folder is None:
        return None
    return next((folder / name for name in ('energyplus.exe', 'energyplus') if (folder / name).exists()), None)


def _column(results, text):
    columns = [c for c in results.columns if text in c]
    assert len(columns) == 1, (text, columns)
    return results[columns[0]]


def _simulate(tmp_path, building, periods, variables):
    """Runs the model with EnergyPlus 25.1 in the run periods ((month, day), (month, day)) of 2002, with the output
    variables (key, name) at each timestep, and returns the results with their date and time."""
    run_period = building.idfobjects['RunPeriod'][0]
    for n, ((begin_month, begin_day), (end_month, end_day)) in enumerate(periods):
        period = run_period if n == 0 else building.copyidfobject(run_period)
        period.Name = f'Run period {n + 1}'
        period.Begin_Month, period.Begin_Day_of_Month, period.Begin_Year = begin_month, begin_day, 2002
        period.End_Month, period.End_Day_of_Month, period.End_Year = end_month, end_day, 2002
    for key, variable in variables:
        building.newidfobject('Output:Variable', Key_Value=key, Variable_Name=variable, Reporting_Frequency='Timestep')
    model = tmp_path / 'model.idf'
    building.saveas(str(model))
    process = subprocess.run([str(_energyplus()), '-d', str(tmp_path / 'out'), '-p', 'run', '-s', 'C', '-r', '-x',
                              '-w', str(SAMPLE_EPW), str(model)], capture_output=True, text=True)
    assert process.returncode == 0, process.stdout[-3000:]
    assert '** Severe' not in (tmp_path / 'out' / 'run.err').read_text(errors='ignore')
    results = pd.read_csv(tmp_path / 'out' / 'run.csv')
    date_time = results['Date/Time'].str.strip()
    return results.assign(date=date_time.str[:5], time=date_time.str[-8:])


@pytest.mark.skipif(not (_energyplus() and SAMPLE_IDF.exists() and SAMPLE_EPW.exists()),
                    reason='needs EnergyPlus 25.1 and the sample files of the repository')
def test_energyplus_changes_the_values_by_season_on_the_days_of_the_cooling_season_of_the_setpoints(tmp_path):
    building = _model(tmp_path)
    # The windows of the sample model are closed (NoVent; since 2026-11-19): the values by season do not depend on
    # them, and EnergyPlus did not converge with them. Their own venting control (that of their AirflowNetwork
    # surfaces) opens them above 24 °C. With the VRF systems sized with them closed on the design days
    # (accim.sim.ems.design_days) and the PMV-based setpoints of 30 April (about 19 and 25 °C), the zones float up to
    # 24 °C in the mornings, the windows open to the outdoor air at 16 °C for some minutes of a timestep, and then the
    # VRF systems heat or not, as the state of the zones at the beginning of the day differs by hundredths of a kelvin:
    # the daily peak of the heating rate alternated between two values on the warmup days of 30 April (0.75 and 3.0 kW
    # in Block1:Zone1, 1.0 and 3.4 kW in Block1:Zone2), and EnergyPlus 25.1 did not converge after 25 warmup days, nor
    # after 100 (a severe error). With the windows closed, both run periods converge in 6 warmup days. (The VRF
    # systems sized before 2026-11-19 with the windows open on the winter design day, for design heating loads of 245
    # and 289 kW instead of 0.85 and 0.96 kW, also heated in these mornings, but with the same peaks on their last
    # warmup days, 3.1 and 3.3 kW.)
    for surface in building.idfobjects['AirflowNetwork:MultiZone:Surface']:
        if surface.Ventilation_Control_Mode:
            surface.Ventilation_Control_Mode = 'NoVent'
    apmv.set_pmv_input_parameters(building, clothing_insulation=CLOTHING, activity_level=ACTIVITY, verbose=False)
    apmv.add_vrf_system(building, verbose=False)
    apmv.apply_epmv_setpoints(building, expectancy_factor=0.7, output_frequencies=['timestep'], verbose=False)
    results = _simulate(tmp_path, building, [((4, 30), (5, 1)), ((9, 30), (10, 2))],
                        [('Sch_Clo_People_Block1_Zone1', 'Schedule Value'),
                         ('Sch_Act_People_Block1_Zone1', 'Schedule Value')])

    # The values at noon of the days 120, 121, 273, 274 and 275. EnergyPlus applies the schedules in the local time
    # of the daylight saving time of the model (from the last Sunday of March to the last Sunday of October), so in
    # the standard time of the results they change at 23:00 of the day before
    noon = results[results['time'] == '12:00:00'].set_index('date').loc[['04/30', '05/01', '09/30', '10/01', '10/02']]
    assert _column(noon, 'SCH_CLO_PEOPLE_BLOCK1_ZONE1:Schedule Value').tolist() == [1.0, 0.5, 0.5, 1.0, 1.0]
    assert _column(noon, 'SCH_ACT_PEOPLE_BLOCK1_ZONE1:Schedule Value').tolist() == [120, 100, 100, 120, 120]
    # The cooling season of the setpoints: the expectancy factor of the ePMV, which is 1 in the heating season
    assert _column(noon, 'Expectancy Factor_Block1_Zone1').tolist() == [1.0, 0.7, 0.7, 1.0, 1.0]


def _ashrae55_clothing(temperature):
    """The clothing insulation of the dynamic model of ASHRAE 55 (Schiavon and Lee, 2013), in clo, from the outdoor air
    temperature at 6 a.m., in °C."""
    if temperature < -5:
        return 1.0
    if temperature < 5:
        return 0.818 - 0.0364 * temperature
    if temperature < 26:
        return 10 ** (-0.1635 - 0.0066 * temperature)
    return 0.46


@pytest.mark.skipif(not (_energyplus() and SAMPLE_IDF.exists() and SAMPLE_EPW.exists()),
                    reason='needs EnergyPlus 25.1 and the sample files of the repository')
def test_energyplus_calculates_the_dynamic_clothing_of_ashrae_55(tmp_path):
    building = _model(tmp_path)
    apmv.set_pmv_input_parameters(building, clothing_insulation='dynamic_ashrae55', verbose=False)
    results = _simulate(tmp_path, building, [((1, 1), (1, 3)), ((7, 1), (7, 3))],
                        [('People Block1:Zone1', 'Zone Thermal Comfort Clothing Value'),
                         ('Environment', 'Site Outdoor Air Drybulb Temperature')])
    clothing = _column(results, 'PEOPLE BLOCK1:ZONE1:Zone Thermal Comfort Clothing Value')
    outdoor = _column(results, 'Site Outdoor Air Drybulb Temperature')

    temperatures = []
    for day, rows in results.groupby('date'):
        # EnergyPlus takes the outdoor air temperature of the first timestep after 6 a.m., and keeps the clothing
        # insulation of that day until then on the next day
        after_six = rows.index[rows['time'] > '06:00:00']
        temperature = outdoor[after_six[0]]
        np.testing.assert_allclose(clothing[after_six], _ashrae55_clothing(temperature), rtol=1e-6)
        temperatures.append(temperature)
    # Three of the four ranges of the model: from -5 to 5 °C, from 5 to 26 °C and above 26 °C
    assert len(temperatures) == 6
    assert min(temperatures) < 5 and any(5 <= t < 26 for t in temperatures) and max(temperatures) >= 26


def _method_schedule(building, values=(1, 2, 1), name='Clothing method'):
    """A schedule of the clothing insulation calculation method: the first value until 30 April, the second one until
    30 September and the third one until the end of the year."""
    building.newidfobject('Schedule:Compact', Name=name, Schedule_Type_Limits_Name='Any Number',
                          **dict(zip([f'Field_{n}' for n in range(1, 10)],
                                     _periods(('4/30', values[0]), ('9/30', values[1]), ('12/31', values[2])))))
    return name


@pytest.mark.parametrize('method', ['ClothingInsulationSchedule', 'DynamicClothingModelASHRAE55',
                                    'CalculationMethodSchedule', 'dynamicclothingmodelashrae55'])
def test_set_clothing_method_sets_the_method_of_every_people_object(tmp_path, method):
    building = _model(tmp_path)
    schedules = {people.Name: people.Clothing_Insulation_Schedule_Name for people in building.idfobjects['People']}
    arguments = {'calculation_method_schedule': _method_schedule(building)} if method.startswith('Calc') else {}

    set_clothing_method(building, method, verbose=False, **arguments)

    for people in building.idfobjects['People']:
        # The method as in the IDD, in any case
        assert people.Clothing_Insulation_Calculation_Method.upper() == method.upper()
        assert people.Clothing_Insulation_Calculation_Method in ('ClothingInsulationSchedule',
                                                                 'DynamicClothingModelASHRAE55',
                                                                 'CalculationMethodSchedule')
        # Without schedule, the People objects keep their clothing insulation schedules
        assert people.Clothing_Insulation_Schedule_Name == schedules[people.Name]
        assert people.Clothing_Insulation_Calculation_Method_Schedule_Name == arguments.get(
            'calculation_method_schedule', '')


def test_set_clothing_method_sets_the_schedules(tmp_path):
    building = _model(tmp_path)
    apmv.set_pmv_input_parameters(building, clothing_insulation=CLOTHING, verbose=False)
    method_schedule = _method_schedule(building)

    set_clothing_method(building, 'ClothingInsulationSchedule', schedule='Sch_Clo_People_Block1_Zone1', verbose=False)
    assert {p.Clothing_Insulation_Schedule_Name for p in building.idfobjects['People']} == {
        'Sch_Clo_People_Block1_Zone1'}

    # The calculation method schedule, and the clothing insulation schedule of the periods of the method 1
    set_clothing_method(building, 'CalculationMethodSchedule', schedule='Sch_Clo_People_Block1_Zone2',
                        calculation_method_schedule=method_schedule, verbose=False)
    for people in building.idfobjects['People']:
        assert people.Clothing_Insulation_Calculation_Method == 'CalculationMethodSchedule'
        assert people.Clothing_Insulation_Calculation_Method_Schedule_Name == method_schedule
        assert people.Clothing_Insulation_Schedule_Name == 'Sch_Clo_People_Block1_Zone2'


@pytest.mark.parametrize('arguments, message', [
    (dict(method='Dynamic'), 'method must be one of'),
    (dict(method='CalculationMethodSchedule'), 'needs calculation_method_schedule'),
    (dict(method='ClothingInsulationSchedule', calculation_method_schedule='Clothing method'),
     "only used with the method 'CalculationMethodSchedule'"),
    (dict(method='DynamicClothingModelASHRAE55', schedule='Clothing method'),
     'does not read the clothing insulation schedule'),
    (dict(method='ClothingInsulationSchedule', schedule='Missing schedule'), r"\['Missing schedule'\] are not in"),
    (dict(method='CalculationMethodSchedule', calculation_method_schedule='Wrong method'),
     r'must have the values 1 .* not \[1.0, 3.0\]'),
])
def test_set_clothing_method_stops_before_changing_the_model(tmp_path, arguments, message):
    building = _model(tmp_path)
    _method_schedule(building)
    _method_schedule(building, values=(1, 3, 1), name='Wrong method')
    before = building.idfstr()

    with pytest.raises(ValueError, match=message):
        set_clothing_method(building, verbose=False, **arguments)
    assert building.idfstr() == before


def test_set_clothing_method_warns_about_a_people_object_without_a_clothing_insulation_schedule(tmp_path):
    building = _model(tmp_path)
    people, _ = _people(building, 'Block1:Zone1')
    people.Clothing_Insulation_Schedule_Name = ''

    with pytest.warns(UserWarning, match="'People Block1:Zone1' has no clothing insulation schedule"):
        set_clothing_method(building, 'ClothingInsulationSchedule', verbose=False)
    # The dynamic model does not need it
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        set_clothing_method(building, 'DynamicClothingModelASHRAE55', verbose=False)


@pytest.mark.parametrize('name, value, message', [
    ('activity_level', 0, 'above 0 W/person, not 0'), ('activity_level', -10.0, 'above 0 W/person'),
    ('clothing_insulation', -1, '0 or more, not -1'), ('air_velocity', -0.1, '0 or more, not -0.1'),
    ('work_efficiency', 3, 'between 0 and 1, not 3'), ('work_efficiency', -0.1, 'between 0 and 1'),
    ('clothing_insulation', float('nan'), '0 or more'), ('air_velocity', float('inf'), '0 or more')])
def test_a_value_that_cannot_be_is_refused(tmp_path, name, value, message):
    building = _model(tmp_path)
    before = building.idfstr()
    given = [value, {'Block1:Zone1': value}]
    if name != 'work_efficiency':
        given += [{'heating_season': value, 'cooling_season': 1}, {'Block1:Zone2': {'heating_season': 1,
                                                                                    'cooling_season': value}}]
    for argument in given:
        with pytest.raises(ValueError, match=f'{name} must be {message}'):
            apmv.set_pmv_input_parameters(building, **{name: argument}, verbose=False)
    assert building.idfstr() == before
    apmv.set_pmv_input_parameters(building, **{name: 1}, verbose=False)


def test_the_dynamic_clothing_is_refused_in_the_zones_with_fanger_thermostats(tmp_path):
    # EnergyPlus stopped (9.4 to 26.2): 'GetPeople Clothing Insulation: Clothing Insulation schedule is not found'
    building = _model(tmp_path)
    apmv.set_pmv_input_parameters(building, clothing_insulation='dynamic_ashrae55', verbose=False)
    before = building.idfstr()
    refused = 'EnergyPlus stops with the dynamic clothing model of ASHRAE 55'
    for function in (apmv.add_vrf_system, apmv.apply_apmv_setpoints):
        with pytest.raises(ValueError, match=refused):
            function(building, verbose=False)
        assert building.idfstr() == before
    apmv.set_pmv_input_parameters(building, clothing_insulation=0.7, verbose=False)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.add_vrf_system(building, verbose=False)
        apmv.apply_apmv_setpoints(building, verbose=False)
    before = building.idfstr()
    building.newidfobject('Schedule:Constant', Name='Always dynamic', Hourly_Value=2)
    for argument in ('dynamic_ashrae55', {'Block1:Zone2': 'dynamic_ashrae55'}):
        with pytest.raises(ValueError, match=refused):
            apmv.set_pmv_input_parameters(building, clothing_insulation=argument, verbose=False)
    with pytest.raises(ValueError, match=refused):
        set_clothing_method(building, 'DynamicClothingModelASHRAE55', verbose=False)
    with pytest.raises(ValueError, match=refused):
        set_clothing_method(building, 'CalculationMethodSchedule', calculation_method_schedule='Always dynamic',
                            verbose=False)
    building.removeidfobject(building.getobject('Schedule:Constant', 'Always dynamic'))
    assert building.idfstr() == before
    # With the schedule in some period of the year, EnergyPlus runs
    _method_schedule(building)
    set_clothing_method(building, 'CalculationMethodSchedule', calculation_method_schedule='Clothing method',
                        verbose=False)


@pytest.mark.skipif(not (_energyplus() and SAMPLE_IDF.exists() and SAMPLE_EPW.exists()),
                    reason='needs EnergyPlus 25.1 and the sample files of the repository')
def test_energyplus_with_the_calculation_method_schedule(tmp_path):
    # The clothing insulation schedule (1 clo) in the heating season and the dynamic model in the cooling season
    building = _model(tmp_path)
    apmv.set_pmv_input_parameters(building, clothing_insulation=1.0, verbose=False)
    set_clothing_method(building, 'CalculationMethodSchedule', calculation_method_schedule=_method_schedule(building),
                        verbose=False)
    results = _simulate(tmp_path, building, [((1, 1), (1, 2)), ((7, 1), (7, 2))],
                        [('People Block1:Zone1', 'Zone Thermal Comfort Clothing Value'),
                         ('Environment', 'Site Outdoor Air Drybulb Temperature')])
    clothing = _column(results, 'PEOPLE BLOCK1:ZONE1:Zone Thermal Comfort Clothing Value')
    outdoor = _column(results, 'Site Outdoor Air Drybulb Temperature')

    # With the method 1, EnergyPlus reports the clothing insulation of the schedule
    assert set(clothing[results['date'].str.startswith('01/')]) == {1.0}
    for day in ('07/01', '07/02'):
        rows = results[results['date'] == day]
        after_six = rows.index[rows['time'] > '06:00:00']
        np.testing.assert_allclose(clothing[after_six], _ashrae55_clothing(outdoor[after_six[0]]), rtol=1e-6)


# The clothing insulation as a function of an outdoor temperature (task H6 of the review of accim 1.2.0) -------------

def _clothing_of_rmot(rmot):
    """A function of the running mean outdoor temperature, to show the argument (not a published model)."""
    return np.clip(1.2 - 0.03 * rmot, 0.4, 1.0)


def _hourly(temperature):
    """A function of the dry-bulb temperature of each hour, whose values differ from hour to hour (not a model)."""
    return 0.5 + temperature / 100


def _schedule_file_values(building, name):
    from accim.sim.schedule_files import schedule_file_path

    return pd.read_csv(schedule_file_path(building, name), float_precision='round_trip')[name].to_numpy()


def test_the_clothing_insulation_as_a_function_of_the_outdoor_temperature(tmp_path):
    from accim.sim.preview import outdoor_metrics

    building = _model(tmp_path)
    apmv.set_pmv_input_parameters(building, clothing_insulation=_clothing_of_rmot, epw=SAMPLE_EPW, verbose=False)
    metrics = outdoor_metrics(SAMPLE_EPW)
    expected = _clothing_of_rmot(metrics['RMOT'].to_numpy())
    for zone in ZONES:
        people, name = _people(building, zone)
        assert people.Clothing_Insulation_Schedule_Name == f'Sch_Clo_{name}'
        assert building.getobject('Schedule:Compact', f'Sch_Clo_{name}') is None
        schedule = building.getobject('Schedule:File', f'Sch_Clo_{name}')
        assert (schedule.Column_Number, schedule.Rows_to_Skip_at_Top, schedule.Number_of_Hours_of_Data,
                schedule.Interpolate_to_Timestep, schedule.Minutes_per_Item) == (1, 1, 8760, 'No', 60)
        # In the folder of the model, named after the schedule, the weather file and the values
        path = Path(schedule.File_Name)
        assert path.parent == tmp_path and path.name.startswith(f'Sch_Clo_{name}_Seville_')
        np.testing.assert_array_equal(_schedule_file_values(building, f'Sch_Clo_{name}'), expected)
        assert people.Thermal_Comfort_Model_1_Type == 'Fanger'
    # clothing_insulation_values gives them without a model
    values = apmv.clothing_insulation_values(_clothing_of_rmot, SAMPLE_EPW)
    assert values.name == 'clothing_insulation' and list(values.index) == list(metrics['datetime'])
    np.testing.assert_array_equal(values.to_numpy(), expected)
    # Another outdoor temperature: the dry-bulb temperature of each hour
    apmv.set_pmv_input_parameters(building, clothing_insulation=_hourly, epw=SAMPLE_EPW,
                                  clothing_outdoor_metric='Tout', verbose=False)
    np.testing.assert_array_equal(_schedule_file_values(building, 'Sch_Clo_People_Block1_Zone1'),
                                  _hourly(metrics['Tout'].to_numpy()))


def _clothing_at_6am(tout):
    """The example of the documentation (section 4.8; decision 1 of the review of accim 1.2.0): ASHRAE 55-2020, Figure
    5-1 (Schiavon & Lee, 2013, equation 4, from 5 to 26 °C), with the outdoor air temperature at 6:00 of each day."""
    ta6 = np.repeat(tout.to_numpy().reshape(-1, 24)[:, 5], 24)
    return np.select([ta6 < -5, ta6 < 5, ta6 < 26], [1.0, 0.818 - 0.0364 * ta6, 10 ** (-0.1635 - 0.0066 * ta6)], 0.46)


def test_a_clothing_function_of_the_outdoor_temperature_at_6am():
    from accim.sim.preview import outdoor_metrics

    # The piecewise model of ASHRAE 55-2020, Figure 5-1 (the values of the proposal A5 of the review)
    temperatures = pd.Series(np.repeat([-10.0, 0.0, 10.0, 20.0, 30.0], 24))
    np.testing.assert_allclose(_clothing_at_6am(temperatures)[::24],
                               [1.0, 0.818, 10 ** (-0.1635 - 0.066), 10 ** (-0.1635 - 0.132), 0.46], rtol=0, atol=1e-12)
    # The sixth value of each day of the Series of 'Tout' is that of 6:00, the clothing insulation of the whole day
    values = apmv.clothing_insulation_values(_clothing_at_6am, SAMPLE_EPW, 'Tout')
    tout = outdoor_metrics(SAMPLE_EPW).set_index('datetime')['Tout']
    at_6am = tout[(tout.index.hour == 6) & (tout.index.minute == 0)]
    assert len(at_6am) == 365
    expected = np.repeat(_clothing_at_6am(pd.Series(np.repeat(at_6am.to_numpy(), 24)))[::24], 24)
    np.testing.assert_array_equal(values.to_numpy(), expected)
    assert 0.46 <= values.min() < values.max() <= 1.0
    # The range of the documentation, with the weather file of Seville of the repository
    present = REPO / 'Seville_Present.epw'
    if present.exists():
        values = apmv.clothing_insulation_values(_clothing_at_6am, present, 'Tout')
        assert values.min() == pytest.approx(0.47, abs=0.005) and values.max() == pytest.approx(0.89, abs=0.005)


def test_a_function_replaces_the_other_values_of_the_clothing_insulation(tmp_path):
    building = _model(tmp_path)
    people, name = _people(building, 'Block1:Zone1')
    apmv.set_pmv_input_parameters(building, clothing_insulation='dynamic_ashrae55', verbose=False)
    apmv.set_pmv_input_parameters(building, clothing_insulation=_clothing_of_rmot, epw=SAMPLE_EPW, verbose=False)
    # The schedule is read again
    assert people.Clothing_Insulation_Calculation_Method == 'ClothingInsulationSchedule'
    first = building.getobject('Schedule:File', f'Sch_Clo_{name}').File_Name
    # The same values, the same file; other values, another file (the first one stays for the models that read it)
    apmv.set_pmv_input_parameters(building, clothing_insulation=_clothing_of_rmot, epw=SAMPLE_EPW, verbose=False)
    assert building.getobject('Schedule:File', f'Sch_Clo_{name}').File_Name == first
    apmv.set_pmv_input_parameters(building, clothing_insulation=_hourly, epw=SAMPLE_EPW, verbose=False)
    second = building.getobject('Schedule:File', f'Sch_Clo_{name}').File_Name
    assert second != first and Path(first).is_file() and Path(second).is_file()
    # A dictionary by season (or a number) replaces it
    apmv.set_pmv_input_parameters(building, clothing_insulation=CLOTHING, verbose=False)
    assert building.getobject('Schedule:File', f'Sch_Clo_{name}') is None
    assert [_value(building, f'Sch_Clo_{name}', day) for day in (120, 121)] == [1.0, 0.5]
    # The values by zone
    apmv.set_pmv_input_parameters(building, clothing_insulation={'Block1:Zone1': _clothing_of_rmot,
                                                                  'Block1:Zone2': 0.7},
                                  epw=SAMPLE_EPW, verbose=False)
    _, other = _people(building, 'Block1:Zone2')
    assert building.getobject('Schedule:File', f'Sch_Clo_{name}') is not None
    assert building.getobject('Schedule:File', f'Sch_Clo_{other}') is None
    assert _fields(building, f'Sch_Clo_{other}') == _periods(('12/31', 0.7))


@pytest.mark.parametrize('arguments, message', [
    (dict(clothing_insulation=_clothing_of_rmot), r'needs the weather file of the simulation \(epw\)'),
    (dict(activity_level=_clothing_of_rmot, epw=SAMPLE_EPW),
     'is a value of clothing_insulation, not of activity_level'),
    (dict(air_velocity={'Block1:Zone1': _clothing_of_rmot}, epw=SAMPLE_EPW),
     'is a value of clothing_insulation, not of air_velocity'),
    (dict(clothing_insulation=_clothing_of_rmot, epw=SAMPLE_EPW, clothing_outdoor_metric='rmot'),
     'clothing_outdoor_metric must be one of'),
    (dict(clothing_insulation=lambda t: 0.5, epw=SAMPLE_EPW),
     'must return one value for each of the 8760 hours of the weather file'),
    (dict(clothing_insulation=lambda t: t - 100, epw=SAMPLE_EPW), 'must be numbers of at least 0 clo'),
    (dict(clothing_insulation=lambda t: 1.0 if t < 15 else 0.5, epw=SAMPLE_EPW),
     r'could not give the clothing insulation of the hourly values of RMOT \(a pandas Series\)'),
])
def test_the_wrong_functions_stop_before_changing_the_model(tmp_path, arguments, message):
    building = _model(tmp_path)
    before = building.idfstr()

    with pytest.raises(ValueError, match=message):
        apmv.set_pmv_input_parameters(building, verbose=False, **arguments)
    assert building.idfstr() == before
    assert not list(tmp_path.glob('*.csv'))


def test_the_clothing_insulation_of_a_function_out_of_the_ranges_warns(tmp_path):
    with pytest.warns(UserWarning, match=r'above 1.5 clo, with which ASHRAE 55-2020 does not use the PMV'):
        apmv.clothing_insulation_values(lambda t: t * 0 + 1.8, SAMPLE_EPW)
    with pytest.warns(UserWarning, match=r'outside 0.0 to 2.0 clo, the range in which ISO 7730:2025'):
        apmv.clothing_insulation_values(lambda t: t * 0 + 2.5, SAMPLE_EPW)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        apmv.clothing_insulation_values(_clothing_of_rmot, SAMPLE_EPW)


@pytest.mark.skipif(not (_energyplus() and SAMPLE_IDF.exists() and SAMPLE_EPW.exists()),
                    reason='needs EnergyPlus 25.1 and the sample files of the repository')
def test_energyplus_reads_the_clothing_insulation_of_a_function(tmp_path):
    building = _model(tmp_path)
    apmv.set_pmv_input_parameters(building, clothing_insulation=_hourly, epw=SAMPLE_EPW, clothing_outdoor_metric='Tout',
                                  verbose=False)
    # EnergyPlus 25.1 reports the clothing insulation of its comfort models (Zone Thermal Comfort Clothing Value) with
    # the methods DynamicClothingModelASHRAE55 and CalculationMethodSchedule, and 0 with ClothingInsulationSchedule:
    # the method of a schedule whose value is always 1 takes the clothing insulation schedule, and reports it
    set_clothing_method(building, 'CalculationMethodSchedule',
                        calculation_method_schedule=_method_schedule(building, values=(1, 1, 1)), verbose=False)
    # January, and July, with the daylight saving time of the model
    results = _simulate(tmp_path, building, [((1, 1), (1, 3)), ((7, 1), (7, 3))],
                        [('People Block1:Zone1', 'Zone Thermal Comfort Clothing Value'),
                         ('Sch_Clo_People_Block1_Zone1', 'Schedule Value')])
    clothing = _column(results, 'PEOPLE BLOCK1:ZONE1:Zone Thermal Comfort Clothing Value').to_numpy()
    schedule = _column(results, 'SCH_CLO_PEOPLE_BLOCK1_ZONE1:Schedule Value').to_numpy()
    values = apmv.clothing_insulation_values(_hourly, SAMPLE_EPW, 'Tout').to_numpy()
    # The hour of the year of each timestep (the end of the timestep, in the standard time of the results)
    days = pd.to_datetime('2002/' + results['date'], format='%Y/%m/%d').dt.dayofyear.to_numpy()
    hours, minutes = (results['time'].str[:2].astype(int).to_numpy(), results['time'].str[3:5].astype(int).to_numpy())
    hour_of_day = np.ceil((hours * 60 + minutes) / 60).astype(int)
    expected = values[(days - 1) * 24 + hour_of_day - 1]
    assert len(clothing) == 6 * 24 * 6
    # The values of the hours of the weather file, in standard time also in July (the CSV file has them all)
    np.testing.assert_allclose(schedule, expected, rtol=0, atol=1e-9)
    np.testing.assert_allclose(clothing, expected, rtol=0, atol=1e-9)
