"""Tests of the schedules that accim adds by their names (:func:`accim.sim.hvac.schedules.give_schedule`): the
schedules of all the types share their names in EnergyPlus, which stops with two of the same name ("duplicate name"), so
one of the model with that name, of any type and in any case, is used as it is (since 2026-12-31)."""
import re
import shutil
import warnings

import pytest

from accim.sim.hvac.schedules import SCHEDULE_TYPES, find_schedule, give_schedule, has_schedule, schedule_values

from .test_comfort_hooks import SAMPLE_IDF, needs_energyplus, needs_idd

ZONE = 'Block1:Zone1'
VRF_MM = dict(script_type='vrf_mm', supply_air_temp_input_method='temperature difference', output_type='standard',
              output_frequencies=['hourly'], keep_existing_outputs=False, setpoint_type='temperature', verbose=False)


def _load(tmp_path, path=SAMPLE_IDF):
    from accim.sim.accis import load_idf

    shutil.copy(path, tmp_path / 'model.idf')
    return load_idf(tmp_path / 'model.idf')


def _constant(idf, name, value):
    """Give the model a Schedule:Constant object instead of the schedule that it may have with that name."""
    _, former = find_schedule(idf, name)
    if former is not None:
        idf.removeidfobject(former)
    return idf.newidfobject('Schedule:Constant', Name=name, Hourly_Value=value)


def _repeated(idf):
    """The names that two schedules of the model have, as EnergyPlus compares them."""
    names = [str(schedule.fieldvalues[1]).strip().upper() for object_type in SCHEDULE_TYPES
             for schedule in idf.idfobjects.get(object_type.upper(), [])]
    return sorted({name for name in names if names.count(name) > 1})


def _call(function, *args, **kwargs):
    """Call a function; the messages of the warnings about the schedules of the model."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        function(*args, **kwargs)
    return [str(w.message) for w in caught if re.match('The schedule .* of the model', str(w.message))]


@needs_idd
def test_give_schedule(tmp_path, recwarn):
    idf = _load(tmp_path)
    always = ('Through: 12/31', 'For: AllDays', 'Until: 24:00,1')
    assert give_schedule(idf, 'New one', *always) is True
    assert find_schedule(idf, ' new ONE ')[0] == 'Schedule:Compact' and has_schedule(idf, 'NEW ONE')
    assert give_schedule(idf, 'NEW ONE', *always) is False
    # Of every type of the IDD of the model
    types = [t for t in SCHEDULE_TYPES if t.upper() in idf.idfobjects and t != 'Schedule:Compact']
    assert len(types) == 6                                         # (Schedule:Year:Rules is of EnergyPlus 26.2)
    recwarn.clear()
    for number, object_type in enumerate(types):
        field = 'Schedule_Name' if 'Export' in object_type else 'Name'
        idf.newidfobject(object_type, **{field: f'One {number}'})
        assert find_schedule(idf, f'ONE {number}')[0] == object_type
        assert give_schedule(idf, f'ONE {number}', *always, any_values=True) is False
    assert not recwarn and _repeated(idf) == []
    # Those of the external interface and of the files have no values that accim can read
    with pytest.warns(UserWarning, match=r"The schedule 'One 2' of the model \(Schedule:File\) has values that accim "
                                         r"cannot read, and accim needs one with that name that is always 1") as said:
        give_schedule(idf, 'One 2', *always)
    assert said[0].filename == __file__
    _constant(idf, 'Another', 0.5)
    with pytest.warns(UserWarning, match=r"The schedule 'ANOTHER' of the model \(Schedule:Constant\) takes the values "
                                         r"0\.5 on the days of the run periods"):
        give_schedule(idf, 'ANOTHER', *always)


@needs_idd
def test_the_accis_uses_the_schedules_of_the_model(tmp_path):
    from accim.sim.accis import add_accis_to_idf

    idf = _load(tmp_path)
    names = {'ON 24/7': 1, 'on': 1, 'Control Type Schedule: always 4': 4, 'ACST_Sch_Block1_Zone1': 26,
             'Vent_SP_Temp': 24}
    for name, value in names.items():
        _constant(idf, name, value)
    assert _call(add_accis_to_idf, idf, **VRF_MM) == []
    assert _repeated(idf) == []
    for name, value in names.items():
        assert find_schedule(idf, name)[0] == 'Schedule:Constant' and schedule_values(idf, name) == {value}
    # The EMS actuators have the type of the schedules, without which EnergyPlus stops
    actuators = {a.Name: a.Actuated_Component_Type for a in idf.idfobjects['EnergyManagementSystem:Actuator']}
    assert actuators['ACST_Act_Block1_Zone1'] == 'Schedule:Constant'
    assert {actuators[name] for name in ('AHST_Act_Block1_Zone1', 'AHST_Act_Block1_Zone2', 'ACST_Act_Block1_Zone2')
            } == {'Schedule:Compact'}


@needs_idd
def test_a_schedule_of_the_model_with_other_values(tmp_path):
    from accim.sim.accis import add_accis_to_idf

    idf = _load(tmp_path)
    # That of the design days too: it is not read, since the thermostats only need theirs on the run periods
    for name, value in {'TypOperativeTempControlSch': 0, 'On 24/7': 0.5, 'AHST_Sch_Block1_Zone2': 7,
                        'Zone CO2 setpoint: Always 900ppm': 800}.items():
        _constant(idf, name, value)
    said = _call(add_accis_to_idf, idf, **VRF_MM)
    # Not that which the EMS sets, nor that which no object uses
    assert sorted(re.match("The schedule '(.*?)' of the model", message)[1] for message in said) == [
        'On 24/7', 'TypOperativeTempControlSch']
    assert 'takes the values 0 on' in max(said) and 'is always 0.5.' in max(said)


@needs_idd
def test_the_availability_schedule_of_the_existing_hvac_systems(tmp_path):
    from accim.sim.hvac.existing import make_available
    from accim.sim.model import AccimModel

    idf = _load(tmp_path)
    idf.removeidfobject(find_schedule(idf, 'On 24/7')[1])
    model = AccimModel(idf, 'ex_ac', 'temperature', verbose=False)
    with pytest.raises(ValueError, match="'On 24' is not a schedule of the model"):
        make_available(model, 'On 24')
    # accim adds it, whatever its capitals, and says when that of the model has other values
    assert _call(make_available, model, 'ON 24/7') == []
    assert schedule_values(idf, 'On 24/7') == {1}
    _constant(idf, 'On 24/7', 0)
    assert len(_call(make_available, model, 'On 24/7')) == 1 and _repeated(idf) == []


@needs_idd
def test_the_setpoints_based_on_the_pmv(tmp_path):
    from accim.sim import apmv

    idf = _load(tmp_path)
    _constant(idf, f'PMV_H_SP_{ZONE}', 0)
    _constant(idf, f'Thermal Comfort Control Type Schedule Name {ZONE}', 0)
    said = _call(apmv.apply_apmv_setpoints, idf, verbose=False)
    assert len(said) == 1 and 'is always 4.' in said[0]              # (the EMS sets the other one)
    assert _repeated(idf) == []
    actuators = {a.Actuated_Component_Unique_Name: a.Actuated_Component_Type
                 for a in idf.idfobjects['EnergyManagementSystem:Actuator']}
    assert actuators[f'PMV_H_SP_{ZONE}'] == 'Schedule:Constant'
    assert actuators[f'PMV_C_SP_{ZONE}'] == 'Schedule:Compact'


@needs_idd
def test_the_inputs_of_the_occupants(tmp_path):
    from accim.sim import apmv
    from accim.sim.schedule_files import write_schedule_file
    from accim.utils.people import get_people_objects

    idf = _load(tmp_path)
    apmv.set_pmv_input_parameters(idf, activity_level=100, verbose=False)
    name = get_people_objects(idf)[0].Activity_Level_Schedule_Name
    assert schedule_values(idf, name) == {100}
    # Those that set_pmv_input_parameters writes replace the schedules with their names, of any type
    _constant(idf, name.upper(), 90)
    apmv.set_pmv_input_parameters(idf, activity_level=110, verbose=False)
    assert find_schedule(idf, name)[0] == 'Schedule:Compact' and schedule_values(idf, name) == {110}
    write_schedule_file(idf, name.lower(), [120] * 8760, 'activity.csv', folder=tmp_path)
    assert find_schedule(idf, name)[0] == 'Schedule:File' and _repeated(idf) == []


@needs_idd
def test_the_occupancy_of_all_the_hours(tmp_path):
    from accim.sim.apmv import set_zones_always_occupied
    from accim.utils.editing import set_occupancy_to_always

    idf = _load(tmp_path)
    for function, name in ((set_zones_always_occupied, 'On'), (set_occupancy_to_always, 'On 24/7')):
        _constant(idf, name.upper(), 1)
        assert _call(function, idf) == [] and _repeated(idf) == []
        _constant(idf, name.lower(), 0)
        said = _call(function, idf)
        assert len(said) == 1 and 'takes the values 0' in said[0] and _repeated(idf) == []


@needs_idd
def test_the_schedule_of_chile(tmp_path):
    from accim.sim.chile_funcs import HEATING_ACTIVATION_SCHEDULE, apply_heating_activation_time_sch

    idf = _load(tmp_path)
    _constant(idf, HEATING_ACTIVATION_SCHEDULE.upper(), 1)
    idf.idfobjects['Schedule:Constant'][-1].Schedule_Type_Limits_Name = 'Fraction'
    idf.saveas(str(tmp_path / 'chile.idf'))
    apply_heating_activation_time_sch(str(tmp_path / 'chile.idf'))
    assert not list(tmp_path.glob('*heat_act_time_added*'))


@needs_idd
@pytest.mark.parametrize('pmv', (False, True))
def test_the_schedule_of_a_virtual_window(tmp_path, pmv):
    """That of the ZoneVentilation objects of a zone, Vent_Sch_<zone>, which the EMS opens and closes."""
    from accim.sim import apmv
    from accim.sim.accis import add_accis_to_idf

    idf = _load(tmp_path, SAMPLE_IDF.with_name('OSM_TestResidentialUnit_v01_onlygeometry_SchNatVent.idf'))
    zone = next(str(vent.Zone_or_Space_Name) for vent in idf.idfobjects['ZoneVentilation:WindandStackOpenArea'])
    idf.newidfobject('Schedule:Compact', Name=f'VENT_SCH_{zone}', Field_1='Through: 12/31', Field_2='For: AllDays',
                     Field_3='Until: 24:00', Field_4=1)
    if pmv:
        assert _call(apmv.apply_apmv_setpoints, idf, mixed_mode=True, verbose=False) == []
    else:
        assert _call(add_accis_to_idf, idf, **VRF_MM) == []
    assert _repeated(idf) == []
    types = {str(a.Actuated_Component_Unique_Name).upper(): a.Actuated_Component_Type
             for a in idf.idfobjects['EnergyManagementSystem:Actuator']
             if str(a.Actuated_Component_Unique_Name).upper().startswith('VENT_SCH_')}
    assert types.pop(f'VENT_SCH_{zone}'.upper()) == 'Schedule:Compact'
    assert set(types.values()) == {'Schedule:Constant'}


@needs_energyplus
def test_in_energyplus(tmp_path):
    """Schedules of the model of another type, of accim and actuated: the results are the same."""
    from accim.sim.accis import add_accis_to_idf, modify_accis
    from .test_verification import _run_energyplus

    results = []
    for number, own in enumerate(({}, {'On 24/7': 1, 'ACST_Sch_Block1_Zone1': 30})):
        folder = tmp_path / str(number)
        folder.mkdir()
        idf = _load(folder)
        for name in own:
            _constant(idf, name, own[name])
        add_accis_to_idf(idf, **VRF_MM)
        modify_accis(idf, comfort_standard=1, category=2, comfort_mode=0)
        eso, _ = _run_energyplus(folder, idf, (7, 8), (7, 8))
        # The hourly values of each output, by its key and variable (its number depends on the order of the objects)
        dictionary, _, data = eso.read_text(encoding='latin-1').partition('End of Data Dictionary')
        names = dict(re.findall(r'(?m)^(\d+),1,(.*?) !Hourly', dictionary))
        values = {name: [] for name in names.values()}
        for number, value in re.findall(r'(?m)^(\d+),(\S+)$', data):
            if number in names:
                values[names[number]].append(float(value))
        results.append(values)
    assert len(results[0]) > 50 and results[0] == results[1]
    cooling = [name for name in results[0] if name.startswith('ACST_SCH_BLOCK1_ZONE1,')]
    assert len(cooling) == 1 and len(set(results[1][cooling[0]])) >= 1 and 30 not in results[1][cooling[0]]
