"""Tests for the inputs of the occupants that the hook of the setpoints of a model reads from its People objects
(:func:`accim.sim.comfort_hooks.kept_people_inputs`), and for their sensors when the People objects get other schedules
after the model was prepared (:func:`accim.sim.comfort_hooks.update_people_sensors`; accim 1.2.0).

The functions that prepare a model for a hook add an EMS sensor of the schedule that the People objects of each zone
have then for each input that the hook reads from them. :func:`accim.sim.apmv.set_pmv_input_parameters` writes new
schedules, which those sensors would not read: ``update_people_sensors`` adds the sensors again for the People objects
as they are. The last tests simulate the sample model with EnergyPlus 25.1, in another process (the Python API of
EnergyPlus is not run in the process of the tests).
"""
import pandas as pd
import pytest

from accim.sim import comfort_hooks as ch
from accim.sim.apmv import set_pmv_input_parameters
from accim.sim.people import set_clothing_method

from ._optional import pythermalcomfort_models
from .test_comfort_hooks import EPW, ZONES, _model, needs_energyplus, needs_idd

SET_SETPOINTS = dict(set_cooling_setpoint=27, set_heating_setpoint=21)
PEOPLE = {'Block1_Zone1': 'People_Block1_Zone1', 'Block1_Zone2': 'People_Block1_Zone2'}


def _sensors(building, prefix):
    """The key and the output variable of the sensors of a prefix, by zone."""
    return {sensor.Name[len(prefix) + 1:]: (sensor.OutputVariable_or_OutputMeter_Index_Key_Name,
                                            sensor.OutputVariable_or_OutputMeter_Name)
            for sensor in building.idfobjects['EnergyManagementSystem:Sensor'] if sensor.Name.startswith(f'{prefix}_')}


def _schedule_outputs(building):
    """The keys of the outputs Schedule Value that a model requests, with their frequencies (but those of the setpoint
    schedules of the ACCIS)."""
    return sorted((output.Key_Value, output.Reporting_Frequency) for output in building.idfobjects['Output:Variable']
                  if output.Variable_Name == 'Schedule Value'
                  and not output.Key_Value.upper().startswith(('AHST_', 'ACST_')))


@needs_idd
@pytest.mark.parametrize('apply, arguments, expected', [
    (ch.apply_set_setpoints, dict(SET_SETPOINTS, met=1.1, clo=0.5, air_speed=0.1), []),
    (ch.apply_set_setpoints, dict(SET_SETPOINTS, method='bisection'), ['met', 'clo', 'air_speed']),
    (ch.apply_set_setpoints, dict(SET_SETPOINTS, method='bisection', clo=0.5), ['met', 'air_speed']),
    (ch.apply_sun2026_setpoints, {}, ['met', 'clo', 'air_speed']),
    # The hook of the ATHB never reads the clothing insulation of the People objects: a number, or its adaptation
    (ch.apply_athb_setpoints, {}, []),
    (ch.apply_athb_setpoints, dict(met=None, air_speed=None), ['met', 'air_speed']),
    (ch.apply_athb_setpoints, dict(met=None, clo=0.7), ['met']),
    (ch.apply_pmv_hook_setpoints, {}, ['met', 'clo', 'air_speed']),
    (ch.apply_pmv_hook_setpoints, dict(met=1.2, air_speed=0.1), ['clo']),
    (ch.apply_pmv_hook_setpoints, dict(met=1.2, clo=0.6, air_speed=0.1), []),
], ids=['set numbers', 'set people', 'set clo', 'sun2026', 'athb', 'athb people', 'athb met', 'pmv', 'pmv clo',
        'pmv numbers'])
def test_the_inputs_that_the_hook_of_a_model_reads_from_its_people_objects(tmp_path, apply, arguments, expected):
    pythermalcomfort_models()
    building = _model(tmp_path)
    # A model without the arguments of a hook: None
    assert ch.kept_people_inputs(building) is None
    assert ch.update_people_sensors(building) == {}
    apply(building, **arguments)
    before = building.idfstr()
    assert ch.kept_people_inputs(building) == expected
    assert building.idfstr() == before
    # They are the inputs of which the hook has no number
    hook = ch.hook_from_model(building)
    names = ('met', 'air_speed') if isinstance(hook, ch.AthbSetpointHook) else ('met', 'clo', 'air_speed')
    assert [name for name in names if getattr(hook, name) is None] == expected


@needs_idd
def test_the_sensors_of_a_hook_read_the_schedules_that_the_people_objects_had(tmp_path):
    pythermalcomfort_models()
    building = _model(tmp_path)
    ch.apply_pmv_hook_setpoints(building)
    old = {prefix: _sensors(building, prefix) for prefix in ('SET_Act', 'SET_Clo', 'SET_Vel')}
    assert all(sorted(sensors) == ZONES for sensors in old.values())
    # New schedules for the People objects: the sensors go on reading those that they had
    set_pmv_input_parameters(building, clothing_insulation=0.7, activity_level=120, air_velocity=0.2, verbose=False)
    assert {prefix: _sensors(building, prefix) for prefix in old} == old
    assert not any(key.startswith('Sch_') for sensors in old.values() for key, _ in sensors.values())

    inputs = ch.update_people_sensors(building)
    for prefix, short, name in (('SET_Act', 'Act', 'activity'), ('SET_Clo', 'Clo', 'clothing'),
                                ('SET_Vel', 'Vel', 'air_speed')):
        assert _sensors(building, prefix) == {zone: (f'Sch_{short}_{PEOPLE[zone]}', 'Schedule Value')
                                              for zone in ZONES}
        assert {zone: values[name] for zone, values in inputs.items()} == {
            zone: f'Sch_{short}_{PEOPLE[zone]}' for zone in ZONES}
    # They are those of the hook made from the model, which reads the People objects as they are
    hook = ch.hook_from_model(building)
    assert inputs == hook.people
    # No sensor twice, and the other sensors of the hook stay
    names = [sensor.Name.upper() for sensor in building.idfobjects['EnergyManagementSystem:Sensor']]
    assert len(names) == len(set(names))
    assert sorted(_sensors(building, 'SET_RH')) == ZONES
    # A second call changes nothing
    before = building.idfstr()
    assert ch.update_people_sensors(building) == inputs
    assert building.idfstr() == before


@needs_idd
def test_update_people_sensors_only_adds_the_sensors_of_the_inputs_that_the_hook_reads(tmp_path):
    pythermalcomfort_models()
    # A hook of the SET with the clothing insulation as a number: the metabolic rate and the air speed of the People
    # objects
    building = _model(tmp_path)
    ch.apply_set_setpoints(building, **SET_SETPOINTS, method='bisection', clo=0.5)
    set_pmv_input_parameters(building, clothing_insulation=0.7, activity_level=120, air_velocity=0.2, verbose=False)
    ch.update_people_sensors(building)
    assert not _sensors(building, 'SET_Clo')
    assert _sensors(building, 'SET_Act') == {zone: (f'Sch_Act_{PEOPLE[zone]}', 'Schedule Value') for zone in ZONES}
    assert _sensors(building, 'SET_Vel') == {zone: (f'Sch_Vel_{PEOPLE[zone]}', 'Schedule Value') for zone in ZONES}
    # The hook of the ATHB, with its own sensors
    (tmp_path / 'athb').mkdir()
    building = _model(tmp_path / 'athb')
    ch.apply_athb_setpoints(building, met=None, air_speed=None)
    assert sorted(_sensors(building, 'ATHB_Act')) == ZONES
    set_pmv_input_parameters(building, activity_level=120, air_velocity=0.2, verbose=False)
    ch.update_people_sensors(building)
    assert _sensors(building, 'ATHB_Act') == {zone: (f'Sch_Act_{PEOPLE[zone]}', 'Schedule Value') for zone in ZONES}
    assert _sensors(building, 'ATHB_Vel') == {zone: (f'Sch_Vel_{PEOPLE[zone]}', 'Schedule Value') for zone in ZONES}
    assert not _sensors(building, 'SET_Act') and not _sensors(building, 'SET_Vel')
    # A model whose hook reads nothing from the People objects does not change
    (tmp_path / 'numbers').mkdir()
    building = _model(tmp_path / 'numbers')
    ch.apply_set_setpoints(building, **SET_SETPOINTS, met=1.1, clo=0.5, air_speed=0.1)
    set_pmv_input_parameters(building, clothing_insulation=0.7, verbose=False)
    before = building.idfstr()
    assert ch.update_people_sensors(building) == {}
    assert building.idfstr() == before


@needs_idd
def test_update_people_sensors_with_the_dynamic_clothing_model(tmp_path):
    pythermalcomfort_models()
    # The clothing insulation of the People objects changes from their schedule to the dynamic clothing model of
    # ASHRAE 55: the sensor of the schedule goes, and that of the clothing insulation that EnergyPlus calculates comes,
    # with a thermal comfort model that reports it (the Pierce model for the SET, as apply_set_setpoints gives it)
    building = _model(tmp_path)
    ch.apply_set_setpoints(building, **SET_SETPOINTS, method='bisection')
    assert sorted(_sensors(building, 'SET_Clo')) == ZONES and not _sensors(building, 'SET_CloValue')
    set_clothing_method(building, 'DynamicClothingModelASHRAE55')
    inputs = ch.update_people_sensors(building)
    assert {values['clothing_source'] for values in inputs.values()} == {'dynamic'}
    assert not _sensors(building, 'SET_Clo')
    assert {variable for _, variable in _sensors(building, 'SET_CloValue').values()} == {
        'Zone Thermal Comfort Clothing Value'}
    for people in building.idfobjects['People']:
        models = [str(getattr(people, f'Thermal_Comfort_Model_{n}_Type')) for n in range(1, 5)]
        assert 'Pierce' in models and 'AdaptiveASH55' in models
    assert ch.hook_from_model(building).clothing_sources == {zone: 'dynamic' for zone in ZONES}
    # And back to a schedule, that of set_pmv_input_parameters
    set_pmv_input_parameters(building, clothing_insulation=0.6, verbose=False)
    ch.update_people_sensors(building)
    assert _sensors(building, 'SET_Clo') == {zone: (f'Sch_Clo_{PEOPLE[zone]}', 'Schedule Value') for zone in ZONES}
    assert not _sensors(building, 'SET_CloValue')


@needs_idd
def test_update_people_sensors_requests_the_outputs_of_the_new_schedules(tmp_path):
    pythermalcomfort_models()
    building = _model(tmp_path)
    ch.apply_pmv_hook_setpoints(building)
    # Without the outputs of the schedules of the People objects, none is requested
    set_pmv_input_parameters(building, clothing_insulation=0.7, verbose=False)
    ch.update_people_sensors(building)
    assert not _schedule_outputs(building)
    # With them (add_people_input_outputs), those of the schedules that the sensors read now are requested with the
    # frequencies of those that they read before
    ch.add_people_input_outputs(building, output_frequencies=['timestep', 'hourly'])
    requested = _schedule_outputs(building)
    assert {key for key, _ in requested if key.startswith('Sch_')} == {f'Sch_Clo_{PEOPLE[zone]}' for zone in ZONES}
    set_pmv_input_parameters(building, activity_level=120, verbose=False)
    ch.update_people_sensors(building)
    new = [(f'Sch_Act_{PEOPLE[zone]}', frequency) for zone in ZONES for frequency in ('Hourly', 'Timestep')]
    assert _schedule_outputs(building) == sorted(requested + new)
    # The outputs of the old schedules stay, and nothing is requested twice
    ch.update_people_sensors(building)
    assert _schedule_outputs(building) == sorted(requested + new)


@needs_idd
def test_update_people_sensors_raises_before_changing_the_model(tmp_path):
    pythermalcomfort_models()
    building = _model(tmp_path)
    ch.apply_pmv_hook_setpoints(building)
    # A People object without the schedule that the hook reads
    building.getobject('People', 'People Block1:Zone1').Air_Velocity_Schedule_Name = ''
    before = building.idfstr()
    with pytest.raises(ValueError, match='The People objects of the zone Block1_Zone1 have no Air Velocity Schedule '
                                         'Name, which the hook of the PMV need'):
        ch.update_people_sensors(building)
    assert building.idfstr() == before
    # A model without the zones of its hook
    (tmp_path / 'zones').mkdir()
    building = _model(tmp_path / 'zones')
    ch.apply_athb_setpoints(building, met=None)
    for sensor in [s for s in building.idfobjects['EnergyManagementSystem:Sensor'] if s.Name.startswith('ATHB_RH_')]:
        building.removeidfobject(sensor)
    before = building.idfstr()
    with pytest.raises(ValueError, match='has not the zones of the hook whose arguments it keeps.*ATHB_RH_<zone>'):
        ch.update_people_sensors(building)
    assert building.idfstr() == before


# EnergyPlus ---------------------------------------------------------------------------------------------------------

def _july_model(folder, change=None, when=None, apply=ch.apply_pmv_hook_setpoints, **arguments):
    """The sample model with the ACCIS and the setpoints of a hook that reads its occupants from the People objects
    (those of the PMV by default), simulated on 15 July, with a change of the People objects before or after the
    setpoints (``when``)."""
    folder.mkdir()
    building = _model(folder)
    run_period = building.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 7, 15
    run_period.End_Month, run_period.End_Day_of_Month = 7, 15
    if when == 'before':
        change(building)
    apply(building, **arguments)
    if when == 'after':
        change(building)
        ch.update_people_sensors(building)
    building.saveas(str(folder / 'hook.idf'))
    return folder / 'hook.idf'


def _clothing(building):
    set_pmv_input_parameters(building, clothing_insulation=0.7, verbose=False)


@needs_energyplus
def test_energyplus_with_the_people_objects_changed_after_the_setpoints_of_a_hook(tmp_path):
    """Measured on 2026-12-10 (EnergyPlus 25.1, pythermalcomfort 4.8.1; 15 July of the sample model in Seville, the
    setpoints of the PMV of -0.5 and 0.5): with the clothing insulation of the model (0.5 clo in summer), the cooling
    setpoints of the two zones were 27.1 to 27.7 °C; with 0.7 clo, 26.0 to 26.6 °C (0.9 to 1.2 K lower in every hour),
    and the electricity for cooling 13 % more (159.7 MJ against 140.9 MJ)."""
    pythermalcomfort_models()
    from accim.sim.energyplus_api import run_simulations

    paths = {'model': _july_model(tmp_path / 'model'),
             'before': _july_model(tmp_path / 'before', _clothing, 'before'),
             'after': _july_model(tmp_path / 'after', _clothing, 'after')}
    tasks = [(path, EPW, {'output_directory': path.parent / 'out', 'kept_hook': True}) for path in paths.values()]
    results = {}
    for name, result in zip(paths, run_simulations(tasks, processes=3)):
        assert result.success, result.error
        results[name] = pd.read_csv(paths[name].parent / 'out' / 'hook.csv')
    # The model whose People objects changed after the setpoints gives, digit by digit, the results of the model
    # prepared with the People objects changed already: its sensors read the new schedules
    assert sorted(results['after'].columns) == sorted(results['before'].columns)
    columns = sorted(results['before'].columns)
    pd.testing.assert_frame_equal(results['after'][columns], results['before'][columns], check_exact=True)
    # And they are others than those of the clothing insulation of the model: lower cooling setpoints with 0.7 clo
    setpoint = [column for column in columns
                if column.startswith('EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_Block1_Zone1')][0]
    assert (results['after'][setpoint] < results['model'][setpoint] - 0.5).all()
    # The People objects keep the adaptive models of the ACCIS, whose running mean outdoor temperatures its sensors
    # read: before accim 1.2.0, set_pmv_input_parameters replaced the first one, and EnergyPlus stopped
    from accim.sim.accis import load_idf

    for people in load_idf(paths['after']).idfobjects['People']:
        models = [str(getattr(people, f'Thermal_Comfort_Model_{n}_Type')) for n in range(1, 4)]
        assert models == ['AdaptiveASH55', 'AdaptiveCEN15251', 'Fanger']


@needs_energyplus
def test_energyplus_alone_with_the_fallback_of_the_ems_and_the_people_objects_changed_after_it(tmp_path):
    """The fallback of the EMS of comfort standard 24 follows the SET of the Pierce model of EnergyPlus, which reads
    the schedules of the People objects: a model with it follows the People objects that changed after the setpoints
    with EnergyPlus alone, without the hook.

    Measured on 2026-12-10 (EnergyPlus 25.1; 15 July of the sample model in Seville): with the clothing insulation of
    the model (0.5 clo in summer), the cooling setpoints of the two zones were 27.8 to 29.0 °C; with 0.7 clo, 26.4 to
    27.5 °C (1.2 to 1.7 K lower in every hour), and the electricity for cooling 13 % more (149.8 MJ against 132.9 MJ).
    """
    from accim.sim.accis import load_idf
    from accim.sim.energyplus_api import run_simulations

    arguments = dict(apply=ch.apply_sun2026_setpoints, ems_fallback=True)
    paths = {'model': _july_model(tmp_path / 'model', **arguments),
             'before': _july_model(tmp_path / 'before', _clothing, 'before', **arguments),
             'after': _july_model(tmp_path / 'after', _clothing, 'after', **arguments)}
    for path in paths.values():
        assert ch.kept_people_inputs(load_idf(path)) == ['met', 'clo', 'air_speed']
    # No hook: the EMS of the models gives the setpoints
    tasks = [(path, EPW, {'output_directory': path.parent / 'out'}) for path in paths.values()]
    results = {}
    for name, result in zip(paths, run_simulations(tasks, processes=3)):
        assert result.success, result.error
        results[name] = pd.read_csv(paths[name].parent / 'out' / 'hook.csv')
    assert sorted(results['after'].columns) == sorted(results['before'].columns)
    columns = sorted(results['before'].columns)
    pd.testing.assert_frame_equal(results['after'][columns], results['before'][columns], check_exact=True)
    for zone in ZONES:
        setpoint = [column for column in columns
                    if column.startswith(f'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_{zone}')][0]
        assert (results['after'][setpoint] < results['model'][setpoint] - 0.8).all()
