"""Tests for the People:Definition and People:Instance objects of EnergyPlus 26.2.

EnergyPlus 26.2 can describe the occupants with a People:Instance object (name, zone, zone list,
space or space list, and schedules) that references a People:Definition object (number of people,
heat gain fractions and thermal comfort models), instead of a People object. EnergyPlus names the
outputs of the instances after the People:Instance object, with the same rules as for People
objects, never after the People:Definition object.

Before, accim only read People objects: scan_zones (now AccimModel) stopped with a ValueError when the
model only had People:Instance objects, setComfFieldsPeople (now set_comfort_models) stopped with an
UnboundLocalError without People objects, and _resolve_targets, the aPMV functions and the hierarchy
functions of accim.utils ignored the People:Instance objects. The tests with EnergyPlus 26.2 are in test_energyplus_versions.py, and the
test of the occupied floor area of the parametric module in
tests/parametric_and_optimisation/test_analysis_floor_area.py.
"""
from types import SimpleNamespace

import pytest

from accim.sim.apmv import (_resolve_targets, get_available_target_names, set_pmv_input_parameters,
                            set_zones_always_occupied)
from accim.sim.model import AccimModel
from accim.sim.people import set_clothing_method, set_comfort_models
from accim.utils import (get_idf_hierarchy_with_people, get_people_definition, get_people_hierarchy,
                         get_people_objects, is_people_instance, set_occupancy_to_always)

COMFORT_MODEL_FIELDS = [f'Thermal_Comfort_Model_{n}_Type' for n in range(1, 8)]


class _Obj(SimpleNamespace):
    """An eppy-like object: its fields can be read as attributes or as items."""

    def __getitem__(self, field):
        return getattr(self, field)


class _ObjectClasses(dict):
    """The idfobjects of eppy, whose class names do not depend on the case."""

    def __getitem__(self, key):
        return super().__getitem__(key.upper())

    def get(self, key, default=None):
        return super().get(key.upper(), default)


class _FakeIDF:
    """A minimal IDF of EnergyPlus 26.2 with the object classes that accim reads for the occupants."""

    CLASSES = ['ZONE', 'ZONELIST', 'SPACE', 'SPACELIST', 'PEOPLE', 'PEOPLE:DEFINITION', 'PEOPLE:INSTANCE',
               'SCHEDULE:COMPACT']

    def __init__(self, objects, classes=CLASSES):
        self.idfobjects = _ObjectClasses({c: [] for c in classes})
        for obj in objects:
            self.idfobjects[obj.key].append(obj)

    def newidfobject(self, key, **fields):
        obj = _Obj(key=key.upper(), **fields)
        self.idfobjects[key].append(obj)
        return obj

    def removeidfobject(self, obj):
        self.idfobjects[obj.key].remove(obj)

    def getobject(self, key, name):
        """As eppy: the object of a class with a name, in any case, or None."""
        return next((obj for obj in self.idfobjects[key] if obj.Name.upper() == name.upper()), None)


def _zone(name):
    return _Obj(key='ZONE', Name=name)


def _zonelist(name, zones):
    fields = {f'Zone_{n}_Name': z for n, z in enumerate(zones, start=1)}
    return _Obj(key='ZONELIST', Name=name, fieldvalues=['ZoneList', name] + zones, **fields)


def _space(name, zone):
    return _Obj(key='SPACE', Name=name, Zone_Name=zone)


def _spacelist(name, spaces):
    fields = {f'Space_{n}_Name': s for n, s in enumerate(spaces, start=1)}
    return _Obj(key='SPACELIST', Name=name, fieldvalues=['SpaceList', name] + spaces, **fields)


def _definition(name, **fields):
    models = {field: '' for field in COMFORT_MODEL_FIELDS}
    models.update(fields)
    return _Obj(key='PEOPLE:DEFINITION', Name=name, **models)


def _instance(name, definition, target):
    # The fields of People:Instance in the IDD of EnergyPlus 26.2 that accim reads or sets
    return _Obj(key='PEOPLE:INSTANCE', Name=name, People_Definition_Name=definition,
                Zone_or_ZoneList_or_Space_or_SpaceList_Name=target, Number_of_People_Schedule_Name='Occupancy',
                Activity_Level_Schedule_Name='Activity', Work_Efficiency_Schedule_Name='',
                Clothing_Insulation_Calculation_Method='', Clothing_Insulation_Calculation_Method_Schedule_Name='',
                Clothing_Insulation_Schedule_Name='', Air_Velocity_Schedule_Name='')


def _people(name, target):
    return _Obj(key='PEOPLE', Name=name, Zone_or_ZoneList_or_Space_or_SpaceList_Name=target,
                Number_of_People_Schedule_Name='Occupancy')


def _two_zone_model(*extra_objects):
    """The two zones of the sample TestModel, each with a People:Instance of one shared People:Definition."""
    return _FakeIDF([
        _zone('Block1:Zone1'), _zone('Block1:Zone2'), _definition('Office Definition'),
        _instance('People Block1:Zone1', 'Office Definition', 'Block1:Zone1'),
        _instance('People Block1:Zone2', 'Office Definition', 'Block1:Zone2'),
        *extra_objects,
    ])


def test_get_people_objects_returns_people_and_people_instances():
    people = _people('Old People', 'Block1:Zone1')
    idf = _two_zone_model(people)

    assert [p.Name for p in get_people_objects(idf)] == ['Old People', 'People Block1:Zone1', 'People Block1:Zone2']
    assert [is_people_instance(p) for p in get_people_objects(idf)] == [False, True, True]


def test_get_people_objects_without_people_instance_class():
    # The IDDs before EnergyPlus 26.2 have no People:Instance objects
    idf = _FakeIDF([_people('People Zone1', 'Zone1')], classes=['PEOPLE'])

    assert [p.Name for p in get_people_objects(idf)] == ['People Zone1']


def test_get_people_definition_ignores_case():
    idf = _two_zone_model()
    instance = _instance('People Zone3', 'OFFICE DEFINITION', 'Zone3')

    assert get_people_definition(idf, instance) is idf.idfobjects['PEOPLE:DEFINITION'][0]
    assert get_people_definition(idf, _instance('People Zone4', 'Missing', 'Zone4')) is None


def test_resolve_targets_uses_the_names_of_the_people_instances():
    # The outputs that the EMS sensors read are named after the People:Instance, not after its People:Definition
    targets = _resolve_targets(_two_zone_model())

    assert targets == [
        {'df_key': 'Block1:Zone1', 'ems_suffix': 'Block1_Zone1', 'sensor_key': 'People Block1:Zone1',
         'zone_name': 'Block1:Zone1', 'occupancy_key': 'People Block1:Zone1',
         'occupancy_variable': 'People Occupant Count', 'instance_keys': ['People Block1:Zone1'],
         'people_names': ['People Block1:Zone1']},
        {'df_key': 'Block1:Zone2', 'ems_suffix': 'Block1_Zone2', 'sensor_key': 'People Block1:Zone2',
         'zone_name': 'Block1:Zone2', 'occupancy_key': 'People Block1:Zone2',
         'occupancy_variable': 'People Occupant Count', 'instance_keys': ['People Block1:Zone2'],
         'people_names': ['People Block1:Zone2']},
    ]


def test_resolve_targets_expands_a_people_instance_of_a_zone_list():
    # EnergyPlus names each instance '<space> <People:Instance name>', and the default space of a zone
    # without Space objects has the name of the zone
    idf = _FakeIDF([
        _zone('Block1:Zone1'), _zone('Block1:Zone2'), _zonelist('Occupied Zones', ['Block1:Zone1', 'Block1:Zone2']),
        _definition('Office Definition'), _instance('Office Occupants', 'Office Definition', 'Occupied Zones'),
    ])

    assert [(t['sensor_key'], t['zone_name']) for t in _resolve_targets(idf)] == [
        ('Block1:Zone1 Office Occupants', 'Block1:Zone1'),
        ('Block1:Zone2 Office Occupants', 'Block1:Zone2'),
    ]
    assert get_available_target_names(idf) == ['Block1:Zone1 Office Occupants', 'Block1:Zone2 Office Occupants']


def _model(idf, setpoint_type='temperature'):
    """The model of set_comfort_models: the IDF, the temperature control and the messages."""
    return SimpleNamespace(idf=idf, setpoint_type=setpoint_type, log=lambda *lines: None)


def test_accim_model_reads_people_instance_objects():
    model = AccimModel(_two_zone_model(), 'vrf_ac', 'temperature', verbose=False)

    assert sorted(model.occupied_zones_orig) == ['Block1:Zone1', 'Block1:Zone2']
    assert model.ems_names == ['Block1_Zone1', 'Block1_Zone2']
    assert model.ems_keys == ['People Block1:Zone1', 'People Block1:Zone2']
    assert model.ems_zones == ['Block1:Zone1', 'Block1:Zone2']


def test_accim_model_rejects_models_without_people_or_people_instances():
    idf = _FakeIDF([_zone('Block1:Zone1'), _definition('Office Definition')])

    with pytest.raises(ValueError, match='The model has no People objects or People:Instance objects'):
        AccimModel(idf, 'vrf_ac', 'temperature', verbose=False)


@pytest.mark.parametrize('setpoint_type, model_3', [('temperature', ''), ('pmv', 'Fanger')])
def test_set_comfort_models_sets_the_comfort_models_in_the_people_definitions(setpoint_type, model_3):
    # Models 4 to 7 are emptied, as in the People objects
    shared = _definition('Office Definition', Thermal_Comfort_Model_4_Type='Pierce', Thermal_Comfort_Model_7_Type='KSU')
    unused = _definition('Unused Definition', Thermal_Comfort_Model_1_Type='KSU')
    idf = _FakeIDF([
        shared, unused,
        _instance('People Block1:Zone1', 'Office Definition', 'Block1:Zone1'),
        _instance('People Block1:Zone2', 'OFFICE DEFINITION', 'Block1:Zone2'),
    ])

    set_comfort_models(_model(idf, setpoint_type))

    assert [getattr(shared, f) for f in COMFORT_MODEL_FIELDS] == [
        'AdaptiveASH55', 'AdaptiveCEN15251', model_3, '', '', '', '']
    # A People:Definition that no People:Instance references does not change
    assert [getattr(unused, f) for f in COMFORT_MODEL_FIELDS] == ['KSU', '', '', '', '', '', '']
    assert len(idf.idfobjects['PEOPLE:INSTANCE']) == 2


def test_set_comfort_models_keeps_the_models_that_an_ems_sensor_reads():
    # EnergyPlus stops without them ("Invalid Output:Variable or Output:Meter Name"): those of the setpoints of the
    # SET, for instance, if the ACCIS is added again
    definition = _definition('Office Definition', Thermal_Comfort_Model_1_Type='KSU',
                             Thermal_Comfort_Model_4_Type='PIERCE')
    idf = _FakeIDF([definition, _instance('People Block1:Zone1', 'Office Definition', 'Block1:Zone1')])
    idf.idfobjects['ENERGYMANAGEMENTSYSTEM:SENSOR'] = [
        _Obj(key='ENERGYMANAGEMENTSYSTEM:SENSOR', Name=name, OutputVariable_or_OutputMeter_Name=output)
        for name, output in (('Out', 'Site Outdoor Air Drybulb Temperature'),
                             ('SET', 'Zone Thermal Comfort Pierce Model Standard Effective Temperature'),
                             # A model that the occupants do not have is not added
                             ('Ce', 'Zone Thermal Comfort ASHRAE 55 Elevated Air Speed Cooling Effect'))]

    set_comfort_models(_model(idf))

    assert [getattr(definition, f) for f in COMFORT_MODEL_FIELDS] == [
        'AdaptiveASH55', 'AdaptiveCEN15251', 'Pierce', '', '', '', '']


@pytest.mark.parametrize('comfort_model, output', [
    ('Fanger', 'Fanger Model PMV'), ('Pierce', 'Pierce Model Standard Effective Temperature'),
    ('KSU', 'KSU Model Thermal Sensation Vote'), ('CoolingEffectASH55', 'ASHRAE 55 Elevated Air Speed Cooling Effect'),
    ('AnkleDraftASH55', 'ASHRAE 55 Ankle Draft PPD')])
def test_each_comfort_model_that_an_ems_sensor_reads_stays(comfort_model, output):
    definition = _definition('Office Definition', Thermal_Comfort_Model_3_Type=comfort_model)
    idf = _FakeIDF([definition, _instance('People Block1:Zone1', 'Office Definition', 'Block1:Zone1')])
    idf.idfobjects['ENERGYMANAGEMENTSYSTEM:SENSOR'] = [
        _Obj(key='ENERGYMANAGEMENTSYSTEM:SENSOR', Name='Read',
             OutputVariable_or_OutputMeter_Name=f'Zone Thermal Comfort {output}')]

    set_comfort_models(_model(idf))

    assert [getattr(definition, f) for f in COMFORT_MODEL_FIELDS] == [
        'AdaptiveASH55', 'AdaptiveCEN15251', comfort_model, '', '', '', '']


def test_set_comfort_models_rejects_a_missing_people_definition():
    idf = _FakeIDF([_instance('People Block1:Zone1', 'Missing Definition', 'Block1:Zone1')])

    with pytest.raises(ValueError, match='references the People:Definition object "Missing Definition"'):
        set_comfort_models(_model(idf))


def test_set_pmv_input_parameters_changes_the_people_instances_and_their_definitions():
    idf = _two_zone_model()

    set_pmv_input_parameters(idf, air_velocity={'Block1:Zone1': 0.3}, work_efficiency=0.0, verbose=False)

    zone1, zone2 = idf.idfobjects['PEOPLE:INSTANCE']
    assert zone1.Air_Velocity_Schedule_Name == 'Sch_Vel_People_Block1_Zone1'
    assert zone2.Air_Velocity_Schedule_Name == ''
    assert zone1.Work_Efficiency_Schedule_Name == 'Sch_Eff_People_Block1_Zone1'
    assert zone2.Work_Efficiency_Schedule_Name == 'Sch_Eff_People_Block1_Zone2'
    schedules = {s.Name: s.Field_3 for s in idf.idfobjects['Schedule:Compact']}
    assert schedules['Sch_Vel_People_Block1_Zone1'] == 'Until: 24:00,0.3'
    assert schedules['Sch_Eff_People_Block1_Zone2'] == 'Until: 24:00,0.0'
    # The thermal comfort models of the instances are in their People:Definition
    assert idf.idfobjects['PEOPLE:DEFINITION'][0].Thermal_Comfort_Model_1_Type == 'Fanger'


def test_set_pmv_input_parameters_sets_the_values_by_season_and_the_dynamic_clothing_of_the_people_instances():
    # In EnergyPlus 26.2, the field Clothing Insulation Calculation Method is in the People:Instance objects
    idf = _two_zone_model()

    set_pmv_input_parameters(idf, activity_level={'heating_season': 120, 'cooling_season': 100},
                             clothing_insulation={'Block1:Zone1': 'dynamic_ashrae55', 'Block1:Zone2': 0.5},
                             verbose=False)

    zone1, zone2 = idf.idfobjects['PEOPLE:INSTANCE']
    assert zone1.Clothing_Insulation_Calculation_Method == 'DynamicClothingModelASHRAE55'
    assert zone1.Clothing_Insulation_Schedule_Name == ''
    assert zone2.Clothing_Insulation_Calculation_Method == ''
    assert zone2.Clothing_Insulation_Schedule_Name == 'Sch_Clo_People_Block1_Zone2'
    activity = idf.getobject('Schedule:Compact', 'Sch_Act_People_Block1_Zone1')
    assert zone1.Activity_Level_Schedule_Name == 'Sch_Act_People_Block1_Zone1'
    assert [activity.Field_1, activity.Field_3, activity.Field_4, activity.Field_6, activity.Field_7,
            activity.Field_9] == ['Through: 4/30', 'Until: 24:00,120', 'Through: 9/30', 'Until: 24:00,100',
                                  'Through: 12/31', 'Until: 24:00,120']
    assert idf.idfobjects['PEOPLE:DEFINITION'][0].Thermal_Comfort_Model_1_Type == 'Fanger'

    # A number sets the method of the clothing insulation schedule again, and replaces the schedule of a previous call
    set_pmv_input_parameters(idf, clothing_insulation=0.7, activity_level=110, verbose=False)
    assert zone1.Clothing_Insulation_Calculation_Method == 'ClothingInsulationSchedule'
    assert zone1.Clothing_Insulation_Schedule_Name == 'Sch_Clo_People_Block1_Zone1'
    assert len([s for s in idf.idfobjects['Schedule:Compact'] if s.Name == 'Sch_Act_People_Block1_Zone1']) == 1
    assert idf.getobject('Schedule:Compact', 'Sch_Act_People_Block1_Zone1').Field_3 == 'Until: 24:00,110'


def test_set_clothing_method_sets_the_fields_of_the_people_instances():
    # The method and its schedule are fields of the People:Instance objects in the IDD of EnergyPlus 26.2
    method = _Obj(key='SCHEDULE:COMPACT', Name='Clothing method',
                  fieldvalues=['Schedule:Compact', 'Clothing method', 'Any Number', 'Through: 4/30', 'For: AllDays',
                               'Until: 24:00,1', 'Through: 12/31', 'For: AllDays', 'Until: 24:00,2'])
    idf = _FakeIDF([_zone('Block1:Zone1'), _definition('Office Definition'),
                    _instance('People Block1:Zone1', 'Office Definition', 'Block1:Zone1'), method],
                   classes=_FakeIDF.CLASSES + ['SCHEDULE:YEAR', 'SCHEDULE:CONSTANT', 'SCHEDULE:FILE'])

    with pytest.warns(UserWarning, match='has no clothing insulation schedule'):
        set_clothing_method(idf, 'CalculationMethodSchedule', calculation_method_schedule='Clothing method',
                            verbose=False)

    instance = idf.idfobjects['PEOPLE:INSTANCE'][0]
    assert instance.Clothing_Insulation_Calculation_Method == 'CalculationMethodSchedule'
    assert instance.Clothing_Insulation_Calculation_Method_Schedule_Name == 'Clothing method'
    # The People:Definition objects do not change
    assert not hasattr(idf.idfobjects['PEOPLE:DEFINITION'][0], 'Clothing_Insulation_Calculation_Method')


def test_always_occupied_functions_change_the_people_instances():
    idf = _two_zone_model(_people('Old People', 'Block1:Zone1'))

    set_zones_always_occupied(idf, verbose=False)
    assert {p.Number_of_People_Schedule_Name for p in get_people_objects(idf)} == {'On'}

    set_occupancy_to_always(idf)
    assert {p.Number_of_People_Schedule_Name for p in get_people_objects(idf)} == {'On 24/7'}


def test_hierarchy_functions_include_the_people_instances():
    idf = _FakeIDF([
        _zone('Block1:Zone1'), _zone('Block1:Zone2'),
        _space('Space 1', 'Block1:Zone1'), _space('Space 2', 'Block1:Zone2'),
        _spacelist('All Spaces', ['Space 1', 'Space 2']),
        _definition('Office Definition'), _instance('Office Occupants', 'Office Definition', 'All Spaces'),
    ])

    assert get_people_hierarchy(idf) == {
        'Office Occupants': {'target_ref': 'All Spaces', 'inferred_type': 'SpaceList',
                             'affected_spaces': ['Space 1', 'Space 2']},
    }
    zones = get_idf_hierarchy_with_people(idf)['zones']
    assert zones['Block1:Zone1']['spaces'] == [{'name': 'Space 1', 'people': 'Office Occupants'}]
    assert zones['Block1:Zone2']['spaces'] == [{'name': 'Space 2', 'people': 'Office Occupants'}]
