"""Tests of what accim refuses in the zones that a thermal comfort (Fanger) thermostat controls
(:mod:`accim.sim.ems.thermal_comfort_zones`, decided by the author on 2026-12-26).

``hvac_off_with_windows_open`` and ``mixed_mode_control='rule'`` of the ACCIS act through its setpoint temperatures,
which such a thermostat does not follow: the schedules get -100 and 100 °C with a window open and the HVAC system goes
on heating and cooling. Until that day only ``AddAccis`` with ``setpoint_type='pmv'`` refused them.
A zone could get them, without a word, with ``modify_accis()``, with the modifiers of the parametric module
(``tests/parametric_and_optimisation/test_thermal_comfort_zone_parameters.py``), with ``AddAccis`` on a model whose
zones keep thermal comfort thermostats of their own, and by getting the thermostat afterwards (the setpoints based on
the PMV, the VRF systems with ``setpoint_type='pmv'``); and check 2 of ``verify_accim_simulation`` passed the setpoints
of such a zone, by the values of the schedules.

The other arguments of the setpoints are not refused there, since the outputs of the ACCIS read them: a warning says
that the heating and the cooling of those zones do not follow them (2027-01-01).

The first tests need no model of eppy (stand-in models with the objects that the module reads), so they also run in
the workflow of GitHub, without EnergyPlus."""
import collections
import os
import types
import warnings

import numpy as np
import pytest

from accim.sim.ems import thermal_comfort_zones as tcz

from .test_pmv_index import _model

HVAC_OFF, CONTROL = 'hvac_off_with_windows_open', 'mixed_mode_control'
ACCIS = dict(supply_air_temp_input_method='temperature difference', output_type='standard',
             output_frequencies=['timestep'], energyplus_version='25.1', verbose=False)
SETPOINTS = dict(output_frequencies=['timestep'], verbose=False)
ZONES = ('Block1_Zone1', 'Block1_Zone2')


# ----------------------------------------------------------------------------------------------------------
# Without a model of eppy
# ----------------------------------------------------------------------------------------------------------

def _object(*values, **attributes):
    """An object of a model as the module reads it: its values ([type, name, ...]) and its name."""
    return types.SimpleNamespace(fieldvalues=list(values), Name=values[1], **attributes)


class _StandIn(types.SimpleNamespace):
    """A model with the objects that the module reads, by type."""

    def getobject(self, object_type, name):
        for obj in self.idfobjects[object_type]:
            if str(obj.Name).upper() == str(name).upper():
                return obj
        return None


def _stand_in(thermostats=(), zone_lists=(), inputs=(), sensors=(), schedules=(), programs=(), **attributes):
    """A model with thermal comfort thermostats (name, zone or ZoneList and, if given, control type schedule),
    ZoneLists (name, zones), the programs of the inputs of some zones of the ACCIS (zone, lines), their EMS sensors of
    the operative temperature (zone of the ACCIS, EnergyPlus zone), Schedule:Constant objects (name, value) and other
    EMS programs (name)."""
    objects = collections.defaultdict(list)
    for name, zone, *schedule in thermostats:
        extra = dict(Thermal_Comfort_Control_Type_Schedule_Name=schedule[0]) if schedule else {}
        objects[tcz.THERMAL_COMFORT_THERMOSTAT].append(_object(tcz.THERMAL_COMFORT_THERMOSTAT, name, zone, **extra))
    objects['ZoneList'] = [_object('ZoneList', name, *zones) for name, zones in zone_lists]
    objects['EnergyManagementSystem:Program'] = [
        _object('EnergyManagementSystem:Program', f'SetInputData_{zone}', *lines) for zone, lines in inputs]
    objects['EnergyManagementSystem:Program'] += [_object('EnergyManagementSystem:Program', name)
                                                  for name in programs]
    objects['EnergyManagementSystem:Sensor'] = [
        _object('EnergyManagementSystem:Sensor', f'{zone}_OpT', key, 'Zone Operative Temperature',
                OutputVariable_or_OutputMeter_Index_Key_Name=key) for zone, key in sensors]
    objects['Schedule:Constant'] = [_object('Schedule:Constant', name, 'Any Number', value)
                                    for name, value in schedules]
    return _StandIn(idfobjects=objects, **attributes)


#: Three zones of the ACCIS: the first has a thermal comfort thermostat of its own and the second that of a ZoneList
SENSORS = (('Zone_A', 'Zone A'), ('Zone_B', 'Zone B'), ('Zone_C', 'Zone C'))
THERMOSTATS = (('Comfort A', 'ZONE A'), ('Comfort of the offices', 'Offices'))
ZONE_LISTS = (('offices', ['Zone b', 'Storage', '']),)


def test_the_thermal_comfort_thermostats_of_each_zone():
    model = _stand_in(THERMOSTATS, ZONE_LISTS)
    # By the name of the zone in capital letters, whatever the case of the names in the objects; a thermostat of a
    # ZoneList is one of each of its zones
    assert tcz.thermal_comfort_thermostats(model) == {
        'ZONE A': ['Comfort A'], 'ZONE B': ['Comfort of the offices'], 'STORAGE': ['Comfort of the offices']}
    assert tcz.thermal_comfort_thermostats(_stand_in()) == {}
    # A zone with two (its own, and that of a list)
    both = _stand_in(THERMOSTATS + (('Another', 'zone b'),), ZONE_LISTS)
    assert tcz.thermal_comfort_thermostats(both)['ZONE B'] == ['Comfort of the offices', 'Another']
    # An IDD without the type (the objects of a model are a dictionary by type)
    assert tcz.thermal_comfort_thermostats(types.SimpleNamespace(idfobjects={})) == {}


def test_the_zones_of_the_accis_with_a_thermal_comfort_thermostat():
    model = _stand_in(THERMOSTATS, ZONE_LISTS, sensors=SENSORS)
    # The EnergyPlus zone of a zone of the ACCIS is the key of its EMS sensor of the operative temperature
    assert tcz.energyplus_zones(model, ['Zone_A', 'Zone_C']) == {'Zone_A': 'Zone A', 'Zone_C': 'Zone C'}
    assert tcz.zones_with_thermostats(model, ['Zone_A', 'Zone_B', 'Zone_C']) == {
        'Zone_A': ['Comfort A'], 'Zone_B': ['Comfort of the offices']}
    assert tcz.zones_with_thermostats(model, ['Zone_C']) == {}
    # With the zones given (AddAccis has them before the model has the sensors), the sensors are not read
    without = _stand_in(THERMOSTATS, ZONE_LISTS)
    assert tcz.zones_with_thermostats(without, ['Z1', 'Z2'], zone_of={'Z1': 'zone a', 'Z2': 'Zone C'}) == {
        'Z1': ['Comfort A']}
    # A model without thermal comfort thermostats: nothing else of it is read
    assert tcz.zones_with_thermostats(types.SimpleNamespace(idfobjects={}), ['Zone_A']) == {}
    # Without the sensor of a zone and without the objects of the occupants (a model that is not whole), the name of
    # the zone as it is: no error (the fifth review of 2026-12-26: a KeyError)
    assert tcz.energyplus_zones(without, ['ZONE A', 'Zone_X']) == {'ZONE A': 'ZONE A', 'Zone_X': 'Zone_X'}
    assert tcz.zones_with_thermostats(without, ['ZONE A', 'Zone_X']) == {'ZONE A': ['Comfort A']}


def test_a_thermostat_whose_control_type_schedule_is_a_constant_0_is_not_counted():
    # 0 is no thermal comfort control: with a Schedule:Constant object of 0 the thermostat controls nothing at any
    # time, the temperature thermostat of the zone follows the setpoint temperatures, and the options work (the
    # fifth review of 2026-12-26: such a zone was refused, and check 2 reported it). The other schedules are not read
    thermostats = (('Comfort A', 'Zone A', 'never'), ('Comfort B', 'Zone B', 'ALWAYS'), ('Comfort C', 'Zone C', 'A '
                   'compact schedule'), ('Comfort D', 'Zone D', 'not a number'), ('Comfort E', 'Zone E'))
    model = _stand_in(thermostats, schedules=(('Never', 0), ('Always', 4), ('Not a number', ''), ('Other', 0)),
                      sensors=SENSORS)
    assert tcz.control_type_schedule(model.idfobjects[tcz.THERMAL_COMFORT_THERMOSTAT][0]) == 'never'
    assert tcz.control_type_schedule(model.idfobjects[tcz.THERMAL_COMFORT_THERMOSTAT][4]) == ''
    assert sorted(tcz.thermal_comfort_thermostats(model)) == ['ZONE B', 'ZONE C', 'ZONE D', 'ZONE E']
    assert tcz.check_options(model, {HVAC_OFF: ['Zone_A'], CONTROL: ['Zone_A']}) is None
    with pytest.raises(ValueError, match=r"the zones \['Zone_B', 'Zone_C'\] have thermal comfort"):
        tcz.check_options(model, {HVAC_OFF: ['Zone_A', 'Zone_B', 'Zone_C']})
    # '0.0' as the text of a field is 0 too
    assert tcz.thermal_comfort_thermostats(_stand_in((('T', 'Z', 'S'),), schedules=(('s', '0.0'),))) == {}


def test_an_option_is_refused_in_the_zones_with_a_thermal_comfort_thermostat():
    model = _stand_in(THERMOSTATS, ZONE_LISTS, sensors=SENSORS)
    with pytest.raises(ValueError) as refused:
        tcz.check_options(model, {HVAC_OFF: ['Zone_A', 'Zone_C']})
    message = str(refused.value)
    assert message.startswith(f'{HVAC_OFF} needs the setpoint temperatures of the ACCIS in control of the zones that '
                              f"get it: the zones ['Zone_A'] have thermal comfort (Fanger) thermostats "
                              f"(['Comfort A']), which control them with setpoints of the PMV")
    assert 'would go on heating and cooling with the windows open' in message
    assert 'mixed_mode=True and mixed_mode_control of accim.sim.apmv.apply_pmv_setpoints' in message
    # What to do: the other zones. Not "remove those thermostats", which leaves without any thermostat a zone whose
    # temperature thermostat the setpoints based on the PMV replaced (the fifth review of 2026-12-26: no coil worked
    # in 432 timesteps of such a model, and nothing said so)
    assert ('with the windows open. Give it only to the zones without those thermostats (zone_arguments of AddAccis '
            'and modify_accis). The setpoints based on the PMV have') in message and 'remove' not in message
    with pytest.raises(ValueError) as refused:
        tcz.check_options(model, {HVAC_OFF: ['Zone_A'], CONTROL: ['Zone_A']}, advice=tcz.PARAMETRIC_ADVICE)
    assert ('The parametric module writes them in all the zones of a model, so this model cannot have them as a '
            'parameter of a study. The setpoints') in str(refused.value) and 'zone_arguments' not in str(refused.value)
    # The mode of the zones, and the name of the model, for AddAccis
    with pytest.raises(ValueError) as refused:
        tcz.check_options(model, {CONTROL: ['Zone_B'], HVAC_OFF: []}, where='office')
    message = str(refused.value)
    assert message.startswith(f"{CONTROL} needs the setpoint temperatures")
    assert "the zones ['Zone_B'] of office have thermal comfort (Fanger) thermostats (['Comfort of the offices'])" in (
        message) and 'would go on heating and cooling with the windows open' in message
    # Both, in one message, with the zones of either
    with pytest.raises(ValueError) as refused:
        tcz.check_options(model, {CONTROL: ['Zone_B', 'Zone_C'], HVAC_OFF: ['Zone_A', 'Zone_B']})
    message = str(refused.value)
    assert message.startswith(f"{CONTROL} and {HVAC_OFF} need the setpoint temperatures of the ACCIS in control of "
                              f"the zones that get them: the zones ['Zone_B', 'Zone_A'] have")
    assert "(['Comfort of the offices', 'Comfort A'])" in message and 'heating and cooling' in message
    # The zones without such a thermostat take them
    assert tcz.check_options(model, {HVAC_OFF: ['Zone_C'], CONTROL: ['Zone_C']}) is None
    # ... and a call that gives no option does not read the model (this one has nothing to read)
    assert tcz.check_options(object(), {HVAC_OFF: [], CONTROL: ()}) is None
    assert tcz.check_options(object(), {}) is None


INPUTS = (('Zone_A', ['set ComfStand = 1', 'set HVACoffVent = 1']),
          ('Zone_B', ['set HVACoffVent = 0', 'set MixedModeCtrl = 1']),
          ('Zone_C', ['set ComfStand = 1', 'set HVACoffVent = 0']))


def test_a_thermal_comfort_thermostat_is_refused_in_the_zones_with_an_option():
    model = _stand_in(inputs=INPUTS, sensors=SENSORS)
    # HVACoffVent = 1 and MixedModeCtrl = 1 are the options
    assert tcz.zones_with_options(model) == {HVAC_OFF: ['Zone_A'], CONTROL: ['Zone_B']}
    assert tcz.zones_with_options(_stand_in()) == {}
    # The EMS reads the names in any case, and True and On are 1 for it
    edited = _stand_in(inputs=(('Zone_A', ['SET hvacoffvent = True']), ('Zone_B', ['set HVACOFFVENT = on']),
                               ('Zone_C', ['set HVACoffVent = False', 'set MIXEDMODECTRL = 1']),
                               ('Zone_D', ['set HVACoffVent = 0.0', 'set HVACoffVentX = 1'])), sensors=SENSORS)
    assert tcz.zones_with_options(edited) == {HVAC_OFF: ['Zone_A', 'Zone_B'], CONTROL: ['Zone_C']}
    # All the zones of the ACCIS (the VRF systems with setpoint_type='pmv' give a thermostat to each one)
    with pytest.raises(ValueError) as refused:
        tcz.check_thermostats(model, "the VRF systems of accim with setpoint_type='pmv'")
    message = str(refused.value)
    assert message.startswith(f"The model has {HVAC_OFF} (the zones ['Zone_A']) and {CONTROL} (the zones "
                              f"['Zone_B']) of the ACCIS, which act through its setpoint temperatures: the thermal "
                              f"comfort (Fanger) thermostats of the VRF systems of accim with setpoint_type='pmv' "
                              f"control their zones with setpoints of the PMV")
    assert 'would go on heating and cooling with the windows open' in message
    assert ('. Take hvac_off_with_windows_open and mixed_mode_control away first (accim.sim.accis.modify_accis with '
            "hvac_off_with_windows_open=False and mixed_mode_control='default'). ") in message
    # Some EnergyPlus zones only (those of the setpoints based on the PMV), in any case
    with pytest.raises(ValueError) as refused:
        tcz.check_thermostats(model, 'the setpoints based on the PMV', ['ZONE B', 'Zone C'])
    message = str(refused.value)
    assert message.startswith(f"The model has {CONTROL} (the zones ['Zone_B']) of the ACCIS, which acts through")
    assert HVAC_OFF not in message.split('The setpoints based on the PMV have')[0]
    assert ('would go on heating and cooling with the windows open. Take mixed_mode_control away first '
            "(accim.sim.accis.modify_accis with mixed_mode_control='default'). ") in message
    # ... and the name of the model, for those of a study
    with pytest.raises(ValueError, match=r'^The model office.idf has mixed_mode_control \(the zones'):
        tcz.check_thermostats(model, 'the setpoints based on the PMV', ['Zone B'], where='office.idf')
    with pytest.raises(ValueError, match=r"^The model has hvac_off_with_windows_open \(the zones \['Zone_A'\]\) of "
                                         r"the ACCIS, which acts through .* Take hvac_off_with_windows_open away "
                                         r"first \(accim.sim.accis.modify_accis with "
                                         r"hvac_off_with_windows_open=False\)\. The setpoints"):
        tcz.check_thermostats(model, 'the setpoints based on the PMV', ['Zone A'])
    # The zones without an option, and the models without the ACCIS, take them
    assert tcz.check_thermostats(model, 'the setpoints based on the PMV', ['Zone C', 'Another zone']) is None
    assert tcz.check_thermostats(_stand_in(), 'the setpoints based on the PMV') is None


def test_the_parameters_of_a_study_are_looked_at_when_they_are_set():
    inputs = tuple((zone, ['set ComfStand = 1']) for zone, _ in SENSORS)
    model = _stand_in(THERMOSTATS, ZONE_LISTS, inputs=inputs, sensors=SENSORS)
    free = _stand_in(inputs=inputs, sensors=SENSORS)
    # 0 takes the option away; any other value among the options, or in the range, gives it to all the zones
    assert tcz.check_parameters([model], {HVAC_OFF: [0.0], 'comfort_mode': [1.0, 2.0]}) is None
    for values in ([0.0, 1.0], [1], (0, 1), [True]):
        with pytest.raises(ValueError, match=rf"^{HVAC_OFF} needs the setpoint temperatures .* the zones "
                                             rf"\['Zone_A', 'Zone_B'\] of the model 2 of the 2 have thermal comfort"):
            tcz.check_parameters([free, model], {HVAC_OFF: values})
    # ... and so with 1 of mixed_mode_control
    assert tcz.check_parameters([model], {CONTROL: [0]}) is None
    for values in ([1], [0, 1.0], (0, 1)):
        with pytest.raises(ValueError, match=rf'^{CONTROL} needs the setpoint temperatures'):
            tcz.check_parameters([model], {CONTROL: values})
    with pytest.raises(ValueError, match=rf'^{HVAC_OFF} and {CONTROL} need the setpoint temperatures'):
        tcz.check_parameters([model], {CONTROL: [1.0], HVAC_OFF: [1.0]})
    # The models without those thermostats take them, and the other parameters do not make it read the models
    assert tcz.check_parameters([free], {CONTROL: [1.0], HVAC_OFF: [0.0, 1.0]}) is None
    assert tcz.check_parameters([object()], {'max_wind_speed': [30.0], 'comfort_mode': [1.0, 2.0]}) is None
    assert tcz.check_parameters([object()], {HVAC_OFF: [0.0]}) is None
    # A study without models, or with what is not a model in their place (buildings=[] made the model of the study
    # a list, and this raised an AttributeError: the fifth review of 2026-12-26)
    for models in ([], [None], [[]], [None, free]):
        assert tcz.check_parameters(models, {CONTROL: [1.0], HVAC_OFF: [0.0, 1.0]}) is None
    # The message names the model: by its file, or by its place among those of the study; and its advice is that of
    # the parametric module, which writes the options in all the zones
    with pytest.raises(ValueError) as refused:
        tcz.check_parameters([free, None, model], {HVAC_OFF: [1.0]})
    assert "the zones ['Zone_A', 'Zone_B'] of the model 2 of the 2 have thermal comfort" in str(refused.value)
    assert 'this model cannot have it as a parameter of a study' in str(refused.value)
    named = _stand_in(THERMOSTATS, ZONE_LISTS, inputs=inputs, sensors=SENSORS, idfname='C:/models/office.idf')
    with pytest.raises(ValueError, match=r"the zones \['Zone_A', 'Zone_B'\] of office.idf have thermal comfort"):
        tcz.check_parameters([named], {CONTROL: [2.0]})
    assert tcz.model_label(named) == 'office.idf' and tcz.model_label(free) == '' and tcz.model_label(None) == ''


def test_which_arguments_change_the_setpoints():
    # Those of the windows, and the two options that are refused, do not
    windows = dict(ventilation_control=4, opening_factor_max_temp_diff=6, opening_factor_min_temp_diff=1,
                   min_opening_factor=0.25, ventilation_setpoint_offset=-1, min_outdoor_temp_offset=7,
                   max_wind_speed=6, hvac_off_with_windows_open=False, mixed_mode_control='default')
    assert not tcz.gives_setpoints({}) and not tcz.gives_setpoints(windows)
    assert not tcz.gives_setpoints({'comfort_standard': None, 'drift_mode': None})
    for name, value in (('comfort_standard', 1), ('category', [1, 2]), ('drift_mode', 'rate'),
                        ('heating_setpoint_minimum', 0), ('custom_slope', 0.3), ('setpoint_tolerance', 0.1)):
        assert tcz.gives_setpoints({**windows, name: value}), name
    # The HVAC mode: full air-conditioning and mixed mode say what the windows do; natural ventilation takes the
    # heating and the cooling away with the setpoints, which these zones do not follow
    assert not tcz.gives_setpoints({'hvac_mode': 0}) and not tcz.gives_setpoints({'hvac_mode': [0.0, 2.0]})
    assert tcz.gives_setpoints({'hvac_mode': 1}) and tcz.gives_setpoints({'hvac_mode': [0.0, 1.0]})
    assert tcz.gives_setpoints({'hvac_mode': (1.0, 2.0)})


def test_the_setpoints_that_a_zone_does_not_follow_are_said_once():
    inputs = tuple((zone, ['set ComfStand = 1']) for zone, _ in SENSORS)
    model = _stand_in(THERMOSTATS, ZONE_LISTS, inputs=inputs, sensors=SENSORS)
    free = _stand_in(inputs=inputs, sensors=SENSORS)
    with pytest.warns(UserWarning) as caught:
        tcz.warn_unused_setpoints(model, ['Zone_A', 'Zone_C', 'Zone_B'])
    [message] = [str(warning.message) for warning in caught]
    assert message.startswith("The zones ['Zone_A', 'Zone_B'] have thermal comfort (Fanger) thermostats (['Comfort A', "
                              "'Comfort of the offices']), which control them with setpoints of the PMV and do not "
                              "follow the setpoint temperatures of the ACCIS. What this call gives to those setpoints "
                              "is in the outputs of the ACCIS")
    assert 'changes neither the heating nor the cooling of these zones' in message
    assert message.endswith("with setpoint_type='temperature'.")
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        tcz.warn_unused_setpoints(model, ['Zone_C'])
        tcz.warn_unused_setpoints(model, [])
        tcz.warn_unused_setpoints(free, ['Zone_A', 'Zone_B', 'Zone_C'])
        # A study: nothing for what only concerns the windows (the models are not read), nor for the other models
        tcz.warn_unused_parameters([object()], {'max_wind_speed': [5.0, 30.0], 'hvac_mode': [0.0, 2.0], CONTROL: [0]})
        tcz.warn_unused_parameters([free, None, []], {'comfort_standard': [1.0, 2.0]})
    # ... and one warning for each model of it that has them, with its name
    named = _stand_in(THERMOSTATS, ZONE_LISTS, inputs=inputs, sensors=SENSORS, idfname='C:/models/office.idf')
    with pytest.warns(UserWarning) as caught:
        tcz.warn_unused_parameters([free, named, None], {'comfort_standard': [1.0, 2.0]})
    [message] = [str(warning.message) for warning in caught]
    assert message.startswith("The zones ['Zone_A', 'Zone_B'] of office.idf have") and 'What a study gives' in message


def test_what_gives_the_thermostats_looks_at_the_options_without_a_model_of_eppy():
    # The gate of the ACCIS and of the VRF systems, and the utility that converts the thermostats, with a stand-in
    # model: these run without EnergyPlus too (the tests of the other ways need the IDD)
    from accim.sim.build import check_pmv_setpoints
    from accim.utils.editing import convert_standard_to_comfort_thermostats

    model = _stand_in(inputs=INPUTS, sensors=SENSORS)
    with pytest.raises(ValueError, match=r"^The model has hvac_off_with_windows_open \(the zones \['Zone_A'\]\) and "
                                         r"mixed_mode_control \(the zones \['Zone_B'\]\) of the ACCIS, .* "
                                         r"thermostats of the VRF systems of accim with setpoint_type='pmv' \(those "
                                         r"of accim.sim.apmv.add_vrf_system too\) control their zones"):
        check_pmv_setpoints(model, 'vrf_ac', 'pmv')
    # With setpoint temperatures the VRF systems give no such thermostat: nothing to refuse
    assert check_pmv_setpoints(model, 'vrf_mm', 'temperature') is None
    assert check_pmv_setpoints(_stand_in(), 'vrf_ac', 'pmv') is None
    with pytest.raises(ValueError, match=r'thermostats of convert_standard_to_comfort_thermostats\(\) control'):
        convert_standard_to_comfort_thermostats(model, 'PMV heating', 'PMV cooling', 'Control type')


# ----------------------------------------------------------------------------------------------------------
# With the sample models
# ----------------------------------------------------------------------------------------------------------

def _snapshot(building):
    """The values of all the objects of a model (idfstr() takes minutes with the EMS code of all the comfort standards
    that add_accis_to_idf() writes)."""
    return [list(obj.fieldvalues) for objects in building.idfobjects.values() for obj in objects]


def _options(building):
    """The inputs of the two options that each zone of the ACCIS has."""
    from accim.sim.ems.inputs import input_programs, read_inputs

    return {zone: {name: value for name, value in read_inputs(program).items() if name in tcz.OPTIONS.values()}
            for zone, program in input_programs(building).items()}


def _accis(tmp_path, script_type='vrf_mm', setpoint_type='pmv', **given):
    """The sample model with the ACCIS (add_accis_to_idf), and then with some arguments of modify_accis."""
    from accim.sim.accis import add_accis_to_idf, modify_accis

    building = _model(tmp_path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(building, script_type=script_type, setpoint_type=setpoint_type, **ACCIS)
        if given:
            modify_accis(building, **given)
    return building


def _refused(call, building, *texts):
    """Check that a call is refused with a ValueError that has some texts, and that it leaves the model as it was."""
    before = _snapshot(building)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        with pytest.raises(ValueError) as refused:
            call()
    for text in texts:
        assert text in str(refused.value), str(refused.value)
    assert _snapshot(building) == before
    return str(refused.value)


def test_modify_accis_refuses_the_options_in_the_zones_with_fanger_thermostats(tmp_path):
    # The ACCIS in mixed mode with setpoint_type='pmv' (add_accis_to_idf, whose zones are in HVAC mode 2): AddAccis
    # refuses both options with it, and modify_accis wrote them, where the Fanger thermostats went on heating and
    # cooling with the windows open (the third and the fourth review of the mixed mode of the setpoints based on the
    # PMV, 2026-12-24 and 2026-12-25)
    from accim.sim.accis import modify_accis

    building = _accis(tmp_path)
    assert tcz.zones_with_thermostats(building, ZONES) == {
        zone: [f"{zone.replace('_', ':')} Comfort Control"] for zone in ZONES}
    both = "the zones ['Block1_Zone2', 'Block1_Zone1'] have thermal comfort (Fanger) thermostats"
    _refused(lambda: modify_accis(building, hvac_off_with_windows_open=True), building,
             f'{HVAC_OFF} needs the setpoint temperatures of the ACCIS', both)
    _refused(lambda: modify_accis(building, mixed_mode_control='rule'), building,
             f'{CONTROL} needs the setpoint temperatures of the ACCIS', both)
    _refused(lambda: modify_accis(building, mixed_mode_control='rule', hvac_off_with_windows_open=True), building,
             f'{CONTROL} and {HVAC_OFF} need the setpoint temperatures of the ACCIS', both)
    # One zone of zone_arguments, by any of its names
    for name in ('Block1:Zone1', 'block1_zone1'):
        _refused(lambda: modify_accis(building, zone_arguments={name: {HVAC_OFF: True}}), building,
                 "the zones ['Block1_Zone1'] have thermal comfort (Fanger) thermostats (['Block1:Zone1 Comfort "
                 "Control'])")
    _refused(lambda: modify_accis(building, hvac_off_with_windows_open=False,
                                  zone_arguments={'Block1:Zone2': {CONTROL: 'rule'}}), building,
             f'{CONTROL} needs', "the zones ['Block1_Zone2'] have")
    assert _options(building) == {zone: {} for zone in ZONES}
    # What takes the option away, or does not name it, is not refused
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        modify_accis(building, hvac_off_with_windows_open=False)
        modify_accis(building, hvac_off_with_windows_open=True, zone_arguments={
            zone: {HVAC_OFF: False} for zone in ('Block1:Zone1', 'Block1:Zone2')})
        modify_accis(building, comfort_standard=2, category=80, comfort_mode=3, setpoint_tolerance=0.2)
    assert _options(building) == {zone: {} for zone in ZONES}

    # A model with such a thermostat in one zone only: the other one takes the options, and a call for all the zones
    # is refused for the first one
    [thermostat] = [t for t in building.idfobjects[tcz.THERMAL_COMFORT_THERMOSTAT]
                    if str(t.Zone_or_ZoneList_Name) == 'Block1:Zone2']
    building.removeidfobject(thermostat)
    _refused(lambda: modify_accis(building, hvac_off_with_windows_open=True), building,
             "the zones ['Block1_Zone1'] have thermal comfort")
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        modify_accis(building, zone_arguments={'Block1:Zone2': {HVAC_OFF: True, CONTROL: 'rule'}})
    assert _options(building) == {'Block1_Zone1': {}, 'Block1_Zone2': {'HVACoffVent': 1, 'MixedModeCtrl': 1}}
    # A call that repeats what a zone has is refused only where the thermostat is: what is refused is the request
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        modify_accis(building, zone_arguments={'Block1:Zone2': {HVAC_OFF: True, CONTROL: 'rule'}})
    # ... also in a zone that has the option already, with its thermostat (a model written by hand)
    from accim.sim.ems.programs import set_program_lines

    program = building.getobject('EnergyManagementSystem:Program', 'SetInputData_Block1_Zone1')
    set_program_lines(program, [str(line).strip() for line in program.fieldvalues[2:] if str(line).strip()]
                      + ['set HVACoffVent = 1'])
    assert _options(building)['Block1_Zone1'] == {'HVACoffVent': 1}
    _refused(lambda: modify_accis(building, zone_arguments={'Block1:Zone1': {HVAC_OFF: True}}), building,
             "the zones ['Block1_Zone1'] have thermal comfort")
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        modify_accis(building, setpoint_tolerance=0.3)
        assert _options(building)['Block1_Zone1'] == {'HVACoffVent': 1}
        modify_accis(building, zone_arguments={'Block1:Zone1': {HVAC_OFF: False}})
    assert _options(building)['Block1_Zone1'] == {}


def test_modify_accis_says_that_the_zones_with_fanger_thermostats_do_not_follow_the_setpoints(tmp_path):
    # The limiter of the drift, a comfort standard or a limit of the setpoints were written in the model of
    # setpoint_type='pmv' without a word, and its heating and cooling were those of before (2027-01-01)
    from accim.sim.accis import modify_accis

    def said(building, **arguments):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            modify_accis(building, **arguments)
        return [str(warning.message) for warning in caught if 'do not follow the setpoint' in str(warning.message)]

    building = _accis(tmp_path)
    for arguments in (dict(comfort_standard=2, category=80, comfort_mode=3), dict(drift_mode='rate'),
                      dict(heating_setpoint_minimum=20), dict(setpoint_tolerance=0.2), dict(hvac_mode=1)):
        [message] = said(building, **arguments)
        assert message.startswith("The zones ['Block1_Zone2', 'Block1_Zone1'] have thermal comfort (Fanger) "
                                  "thermostats (['Block1:Zone2 Comfort Control', 'Block1:Zone1 Comfort Control'])")
        assert 'What this call gives' in message
    # Only the zones that get them
    [message] = said(building, zone_arguments={'Block1:Zone1': {'category': 90}, 'Block1:Zone2': {'max_wind_speed': 5}})
    assert message.startswith("The zones ['Block1_Zone1'] have")
    # What concerns the windows acts there, and the models whose zones follow the setpoints say nothing
    assert said(building, hvac_mode=2, ventilation_control=4, max_wind_speed=6, min_outdoor_temp_offset=7) == []
    assert said(building) == []
    assert said(_accis(tmp_path, setpoint_type='temperature'), comfort_standard=2, category=80, comfort_mode=3) == []


@pytest.mark.parametrize('apply', ['apply_apmv_setpoints', 'apply_epmv_setpoints', 'apply_pmv_setpoints'])
def test_the_setpoints_based_on_the_pmv_refuse_the_zones_of_the_accis_with_an_option(tmp_path, apply):
    # The ACCIS in mixed mode with its setpoint temperatures and hvac_off_with_windows_open: the setpoints replaced the
    # thermostats of its zones with thermal comfort ones, and said nothing (the fourth review, 2026-12-25)
    from accim.sim import apmv
    from accim.sim.accis import modify_accis

    building = _accis(tmp_path, setpoint_type='temperature', hvac_mode=2, ventilation_control=2,
                      zone_arguments={'Block1:Zone1': {HVAC_OFF: True}})
    assert tcz.zones_with_options(building) == {HVAC_OFF: ['Block1_Zone1']}
    assert not building.idfobjects[tcz.THERMAL_COMFORT_THERMOSTAT]
    _refused(lambda: getattr(apmv, apply)(building, **SETPOINTS), building,
             f"The model has {HVAC_OFF} (the zones ['Block1_Zone1']) of the ACCIS, which acts through its setpoint "
             f"temperatures: the thermal comfort (Fanger) thermostats of the setpoints based on the PMV",
             'Take hvac_off_with_windows_open away first')
    # Without the option, the model is taken (and its zones get their thermal comfort thermostats)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        modify_accis(building, zone_arguments={'Block1:Zone1': {HVAC_OFF: False}})
        getattr(apmv, apply)(building, **SETPOINTS)
    assert len(building.idfobjects[tcz.THERMAL_COMFORT_THERMOSTAT]) == 2
    # ... and then the option is refused: the two orders of the calls have the same answer
    _refused(lambda: modify_accis(building, hvac_off_with_windows_open=True), building,
             f'{HVAC_OFF} needs the setpoint temperatures of the ACCIS')


def test_what_gives_thermal_comfort_thermostats_refuses_the_zones_of_the_accis_with_an_option(tmp_path):
    # Both options, which the advice of the message takes away; and the other functions of accim that give thermal comfort
    # thermostats to the zones of a model: the VRF systems with setpoint_type='pmv' (add_vrf_system of accim.sim.apmv,
    # and the ACCIS added again) and convert_standard_to_comfort_thermostats of accim.utils
    from accim.sim import apmv
    from accim.sim.accis import add_accis_to_idf, modify_accis
    from accim.utils.editing import convert_standard_to_comfort_thermostats

    building = _accis(tmp_path, setpoint_type='temperature', hvac_mode=2, ventilation_control=2,
                      mixed_mode_control='rule', hvac_off_with_windows_open=True)
    assert tcz.zones_with_options(building) == {HVAC_OFF: ['Block1_Zone2', 'Block1_Zone1'],
                                                CONTROL: ['Block1_Zone2', 'Block1_Zone1']}
    how = ('Take hvac_off_with_windows_open and mixed_mode_control away first (accim.sim.accis.modify_accis with '
           "hvac_off_with_windows_open=False and mixed_mode_control='default').")
    _refused(lambda: apmv.apply_apmv_setpoints(building, **SETPOINTS), building,
             f"The model has {HVAC_OFF} (the zones ['Block1_Zone2', 'Block1_Zone1']) and {CONTROL} (the zones "
             f"['Block1_Zone2', 'Block1_Zone1']) of the ACCIS, which act through its setpoint temperatures", how)
    vrf = "the thermal comfort (Fanger) thermostats of the VRF systems of accim with setpoint_type='pmv'"
    _refused(lambda: apmv.add_vrf_system(building, verbose=False), building, vrf, how)
    _refused(lambda: add_accis_to_idf(building, script_type='vrf_mm', setpoint_type='pmv', **ACCIS), building, vrf)
    _refused(lambda: convert_standard_to_comfort_thermostats(building, 'PMV heating', 'PMV cooling', 'Control type'),
             building, 'the thermal comfort (Fanger) thermostats of convert_standard_to_comfort_thermostats()')
    # Nothing has given the model a thermal comfort thermostat
    assert not building.idfobjects[tcz.THERMAL_COMFORT_THERMOSTAT]
    # With setpoint temperatures the VRF systems give none, so the gate of the ACCIS has nothing to refuse here
    from accim.sim.build import check_pmv_setpoints

    assert check_pmv_setpoints(building, 'vrf_mm', 'temperature') is None
    # The ACCIS added again to the model keeps the options, and the refusal
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(building, script_type='vrf_mm', setpoint_type='temperature', **ACCIS)
    assert tcz.zones_with_options(building)[CONTROL] == ['Block1_Zone2', 'Block1_Zone1']
    _refused(lambda: apmv.apply_apmv_setpoints(building, **SETPOINTS), building, how)
    # The advice of the message works: one option at a time, and then the model takes the setpoints
    modify_accis(building, hvac_off_with_windows_open=False)
    _refused(lambda: apmv.apply_apmv_setpoints(building, **SETPOINTS), building,
             "Take mixed_mode_control away first (accim.sim.accis.modify_accis with mixed_mode_control='default').")
    modify_accis(building, mixed_mode_control='default')
    assert tcz.zones_with_options(building) == {}
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        apmv.apply_apmv_setpoints(building, **SETPOINTS)
    assert len(building.idfobjects[tcz.THERMAL_COMFORT_THERMOSTAT]) == 2


def test_the_zones_are_found_without_their_sensors_too(tmp_path):
    # The EnergyPlus zone of a zone of the ACCIS is the key of its EMS sensor <zone>_OpT; without it, that of its
    # target (the People objects of the model)
    from accim.sim.accis import modify_accis

    building = _accis(tmp_path)
    expected = {zone: [f"{zone.replace('_', ':')} Comfort Control"] for zone in ZONES}
    assert tcz.energyplus_zones(building, ZONES) == {zone: zone.replace('_', ':') for zone in ZONES}
    for sensor in [sensor for sensor in building.idfobjects['EnergyManagementSystem:Sensor']
                   if str(sensor.Name) in [f'{zone}_OpT' for zone in ZONES]]:
        building.removeidfobject(sensor)
    assert tcz.energyplus_zones(building, ZONES) == {zone: zone.replace('_', ':') for zone in ZONES}
    assert tcz.zones_with_thermostats(building, ZONES) == expected
    _refused(lambda: modify_accis(building, hvac_off_with_windows_open=True), building, f'{HVAC_OFF} needs')


def _add_accis(folder, name, script_type, **given):
    """Run AddAccis on an IDF of a folder; return the output IDFs that it writes."""
    from accim.sim.accis import AddAccis

    for existing in os.listdir(folder):
        if '[' in existing:
            os.remove(folder / existing)
    cwd = os.getcwd()
    os.chdir(folder)
    try:
        arguments = dict(idfs=[name], script_type=script_type, supply_air_temp_input_method='temperature difference',
                         output_type='standard', output_frequencies=['timestep'], keep_existing_outputs=False,
                         energyplus_version='25.1', setpoint_type='temperature', comfort_standard=[1], category=[2],
                         comfort_mode=[3], hvac_mode=[2], ventilation_control=[2], confirm=True, verbose=False)
        arguments.update(given)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            AddAccis(**arguments)
    finally:
        os.chdir(cwd)
    _add_accis.warnings = [str(warning.message) for warning in caught]
    return sorted(existing for existing in os.listdir(folder) if '[' in existing)


def _give_own_thermal_comfort_thermostats(building, zones=('Block1:Zone1', 'Block1:Zone2')):
    """Give some zones of a model thermal comfort thermostats of their own (as a model that controls them with the
    PMV), beside their temperature thermostats."""
    for zone in zones:
        building.newidfobject('Schedule:Constant', Name=f'{zone} comfort control type', Hourly_Value=4)
        for side, value in (('heating', -0.5), ('cooling', 0.5)):
            building.newidfobject('Schedule:Constant', Name=f'{zone} {side} PMV', Hourly_Value=value)
        building.newidfobject('ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint', Name=f'{zone} own Fanger',
                              Fanger_Thermal_Comfort_Heating_Schedule_Name=f'{zone} heating PMV',
                              Fanger_Thermal_Comfort_Cooling_Schedule_Name=f'{zone} cooling PMV')
        building.newidfobject(
            tcz.THERMAL_COMFORT_THERMOSTAT, Name=f'{zone} own comfort control', Zone_or_ZoneList_Name=zone,
            Thermal_Comfort_Control_Type_Schedule_Name=f'{zone} comfort control type',
            Thermal_Comfort_Control_1_Object_Type='ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint',
            Thermal_Comfort_Control_1_Name=f'{zone} own Fanger')


def test_add_accis_refuses_the_options_in_the_zones_that_keep_a_fanger_thermostat(tmp_path):
    # A model with its own HVAC systems (the one with PTACs of the golden master) whose zones have thermal comfort
    # thermostats of their own. With existing_hvac_operative_temperature_control=False the ACCIS leaves them, with a
    # warning: AddAccis wrote both options in those zones (it refused them with setpoint_type='pmv' only; the fourth
    # review, 2026-12-25)
    from accim.sim.accis import load_idf

    from .golden_master import runner

    building = load_idf(str(runner.copy_input_model('exptac', tmp_path)))
    _give_own_thermal_comfort_thermostats(building)
    for name in os.listdir(tmp_path):
        if name.endswith('.idf'):
            os.remove(tmp_path / name)
    building.saveas(str(tmp_path / 'own.idf'))
    kept = dict(existing_hvac_operative_temperature_control=False)
    for given, texts in (
            (dict(hvac_off_with_windows_open=True),
             (f'{HVAC_OFF} needs', "the zones ['Block1_Zone2', 'Block1_Zone1'] of own have thermal comfort (Fanger) "
                                   "thermostats (['Block1:Zone2 own comfort control', 'Block1:Zone1 own comfort "
                                   "control'])")),
            (dict(mixed_mode_control='rule'), (f'{CONTROL} needs', 'of own have thermal comfort')),
            (dict(zone_arguments={'Block1:Zone1': {HVAC_OFF: True, CONTROL: 'rule'}}),
             (f'{CONTROL} and {HVAC_OFF} need', "the zones ['Block1_Zone1'] of own have thermal comfort")),
            # The option for all the zones, but for one that keeps its thermostat: the other one keeps its own too
            (dict(hvac_off_with_windows_open=True, zone_arguments={'Block1:Zone1': {HVAC_OFF: False}}),
             (f'{HVAC_OFF} needs', "the zones ['Block1_Zone2'] of own have thermal comfort"))):
        with pytest.raises(ValueError) as refused:
            _add_accis(tmp_path, 'own.idf', 'ex_mm', **kept, **given)
        for text in texts:
            assert text in str(refused.value), str(refused.value)
        # ... before any output IDF is written
        assert sorted(name for name in os.listdir(tmp_path) if name.endswith('.idf')) == ['own.idf']
    # Without the options the model is taken as before, with its thermostats (and the warning of the ACCIS)
    [output] = _add_accis(tmp_path, 'own.idf', 'ex_mm', **kept)
    written = load_idf(str(tmp_path / output))
    assert len(written.idfobjects[tcz.THERMAL_COMFORT_THERMOSTAT]) == 2 and _options(written) == {
        zone: {} for zone in ZONES}
    # With existing_hvac_operative_temperature_control=True (the default) the ACCIS removes the thermal comfort
    # thermostats of the occupied zones, which follow its setpoints: the options work there, and are taken
    [output] = _add_accis(tmp_path, 'own.idf', 'ex_mm', hvac_off_with_windows_open=True, mixed_mode_control='rule')
    written = load_idf(str(tmp_path / output))
    assert not written.idfobjects[tcz.THERMAL_COMFORT_THERMOSTAT]
    assert _options(written) == {zone: {'HVACoffVent': 1, 'MixedModeCtrl': 1} for zone in ZONES}


def test_add_accis_gives_the_options_with_the_vrf_systems_to_a_model_that_had_fanger_thermostats(tmp_path):
    # The VRF systems of accim with setpoint temperatures replace the thermal comfort thermostats of a model (since
    # later on 2026-12-26; until then they stayed, and the options were refused in their zones)
    from accim.sim.accis import load_idf

    (tmp_path / 'source').mkdir()
    building = _model(tmp_path / 'source')
    _give_own_thermal_comfort_thermostats(building, zones=('Block1:Zone2',))
    building.saveas(str(tmp_path / 'own.idf'))
    [output] = _add_accis(tmp_path, 'own.idf', 'vrf_mm', hvac_off_with_windows_open=True)
    written = load_idf(str(tmp_path / output))
    assert not written.idfobjects[tcz.THERMAL_COMFORT_THERMOSTAT]
    assert _options(written) == {zone: {'HVACoffVent': 1} for zone in ZONES}


def test_add_accis_with_the_thermostats_of_the_pmv_takes_the_options_of_an_output_idf_away(tmp_path):
    # An output IDF of AddAccis with both options, given to AddAccis again with setpoint_type='pmv' (its VRF systems
    # give thermal comfort thermostats to the zones, which leave no room for the options). AddAccis writes its ACCIS
    # in full, so what the first call gave goes, as with setpoint_type='temperature'. Until 2026-12-26 it wrote an
    # output IDF with the thermostats and the options, which did nothing
    import shutil

    from accim.sim.accis import load_idf

    from .test_pmv_index import SAMPLE_IDF

    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    [output] = _add_accis(tmp_path, 'model.idf', 'vrf_mm', hvac_off_with_windows_open=True, mixed_mode_control='rule')
    (tmp_path / 'again').mkdir()
    shutil.copy(tmp_path / output, tmp_path / 'again' / 'with_options.idf')
    shutil.copy(SAMPLE_IDF, tmp_path / 'again' / 'plain.idf')
    cwd = os.getcwd()
    os.chdir(tmp_path / 'again')
    try:
        from accim.sim.accis import AddAccis

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            AddAccis(idfs=['plain.idf', 'with_options.idf'], script_type='vrf_mm',
                     supply_air_temp_input_method='temperature difference', output_type='standard',
                     output_frequencies=['timestep'], keep_existing_outputs=False, energyplus_version='25.1',
                     setpoint_type='pmv', comfort_standard=[1], category=[2], comfort_mode=[3], hvac_mode=[0],
                     ventilation_control=[0], confirm=True, verbose=False)
    finally:
        os.chdir(cwd)
    assert not [warning for warning in caught if 'No output IDFs' in str(warning.message)]
    written = sorted(name for name in os.listdir(tmp_path / 'again') if '[' in name)
    assert [name.split('[')[0] for name in written] == ['plain', 'with_options']
    models = [load_idf(str(tmp_path / 'again' / name)) for name in written]
    for model in models:
        assert len(model.idfobjects[tcz.THERMAL_COMFORT_THERMOSTAT]) == 2
        assert _options(model) == {zone: {} for zone in ZONES}
        assert not [program for program in model.idfobjects['EnergyManagementSystem:Program']
                    if program.Name.startswith(('ApplyHVACoff', 'ApplyWindowRule', 'InitWindowRule'))]
    # The programs of the ACCIS are those of the model that never had them
    programs = [{str(program.Name): [str(line).strip() for line in program.fieldvalues[2:] if str(line).strip()]
                 for program in model.idfobjects['EnergyManagementSystem:Program']} for model in models]
    assert programs[0] == programs[1]


# ----------------------------------------------------------------------------------------------------------
# Check 2 of verify_accim_simulation
# ----------------------------------------------------------------------------------------------------------

def _zone_with_the_option_and_a_fanger_thermostat(tmp_path, output_type='standard'):
    """An output IDF of AddAccis of the sample model in mixed mode, whose first zone has hvac_off_with_windows_open,
    and then a thermal comfort thermostat written by hand, which accim no longer gives to it."""
    from accim.sim.people import add_thermal_comfort_model

    from .test_verification_hvac_off import ARGUMENTS, OPTION
    from .test_verification import _add_accis as add_accis

    building = add_accis(tmp_path, 'timestep', OPTION, output_type=output_type, **ARGUMENTS)
    _give_own_thermal_comfort_thermostats(building, zones=('Block1:Zone1',))
    # The thermostat needs the PMV of the occupants of its zone
    add_thermal_comfort_model(building, 'Fanger', verbose=False)
    return building


def _window_components(building, zone):
    """The components (and the output) of the windows of a zone that the EMS opens."""
    from accim.sim.ems.programs import zone_windows
    from accim.utils import verification

    by_name = {str(actuator.Name).upper(): actuator
               for actuator in building.idfobjects['EnergyManagementSystem:Actuator']}
    actuators = [by_name[f'{window}{verification._WINDOW_ACTUATOR_SUFFIX}'.upper()]
                 for window in zone_windows(building, zone)]
    assert actuators and not any('SCHEDULE' in str(a.Actuated_Component_Type).upper() for a in actuators)
    return [str(actuator.Actuated_Component_Unique_Name) for actuator in actuators]


def test_check_2_does_not_pass_the_setpoints_of_a_zone_with_a_fanger_thermostat(tmp_path):
    # The schedules of the setpoint temperatures of the zone have -100 and 100 °C in every timestep with a window
    # open, as the option gives them, and the thermostat that controls the zone does not follow them: until 2026-12-26
    # Check2_NoSetpoints had no mismatch (the third review of 2026-12-24)
    from accim.utils import verification

    from .test_verification import _frame, _timestamps

    building = _zone_with_the_option_and_a_fanger_thermostat(tmp_path)
    zone = ZONES[0]
    components = _window_components(building, zone)
    timestamps = _timestamps(begin='05/01', days=1)
    opened = np.zeros(len(timestamps))
    opened[60:90] = 0.5

    def outputs(**more):
        columns = {(component, 'AFN Surface Venting Window or Door Opening Factor', ''): opened
                   for component in components}
        columns[(f'AHST_Sch_{zone}', 'Schedule Value', '')] = np.where(opened > 0, -100.0, 20.0)
        columns[(f'ACST_Sch_{zone}', 'Schedule Value', '')] = np.where(opened > 0, 100.0, 25.0)
        columns.update({(key, 'Schedule Value', ''): values for key, values in more.items()})
        return {'Timestep': _frame(timestamps, columns)}

    def setpoints(lines):
        return [line for line in lines if 'Check2_NoSetpoints' in line]

    mismatches, lines = verification._hvac_off_mismatches(building, outputs(), 1e-3)
    assert len(mismatches) == 30 and {row['check'] for row in mismatches} == {'Check2_NoSetpoints'}
    assert {row['zone_or_window'] for row in mismatches} == {zone}
    assert [row['timestep'] for row in mismatches] == [timestamps[position].strip() for position in range(60, 90)]
    assert all("the thermal comfort (Fanger) thermostat 'Block1:Zone1 own comfort control' controls the zone with "
               "setpoints of the PMV" in row['description'] for row in mismatches)
    [line] = setpoints(lines)
    assert line.startswith(f"  '{zone}' Check2_NoSetpoints (its thermostat while one of its windows has an opening: "
                           f"the thermal comfort (Fanger) thermostat 'Block1:Zone1 own comfort control'")
    # ... in all of them, since the outputs have not the control type schedule of the thermostat: the line says so
    assert line.endswith('): 30 mismatch(es) in 30 timesteps; its control type schedule is not in the outputs at '
                         'timestep frequency, and is taken as other than 0 in all of them')
    assert verification._COMPARED.search(line)

    # With the values of that schedule in the outputs, the timesteps in which it is 0 are not of that thermostat (it
    # controls nothing then): in them the schedules of the setpoints are compared, as in any zone
    control = np.full(len(timestamps), 4.0)
    control[60:70] = 0.0
    mismatches, lines = verification._hvac_off_mismatches(
        building, outputs(**{'Block1:Zone1 comfort control type': control}), 1e-3)
    assert [row['timestep'] for row in mismatches] == [timestamps[position].strip() for position in range(70, 90)]
    structural, heating, cooling = setpoints(lines)
    assert structural.endswith('): 20 mismatch(es) in 30 timesteps')
    assert heating.endswith('): 0 mismatch(es) in 10 timesteps') and 'the heating setpoint of its thermostat' in heating
    assert cooling.endswith('): 0 mismatch(es) in 10 timesteps') and 'the cooling setpoint of its thermostat' in cooling

    # A thermostat whose control type schedule is a Schedule:Constant object of 0 controls nothing at any time: the
    # zone is as any other (the fifth review of 2026-12-26: 78 false mismatches in a simulation that was right)
    [schedule] = [s for s in building.idfobjects['Schedule:Constant']
                  if str(s.Name) == 'Block1:Zone1 comfort control type']
    schedule.Hourly_Value = 0
    mismatches, lines = verification._hvac_off_mismatches(building, outputs(), 1e-3)
    assert mismatches == []
    assert [line.split('): ')[1] for line in setpoints(lines)] == ['0 mismatch(es) in 30 timesteps'] * 2
    schedule.Hourly_Value = 4

    # The thermostat of a ZoneList with the zone
    for thermostat in list(building.idfobjects[tcz.THERMAL_COMFORT_THERMOSTAT]):
        building.removeidfobject(thermostat)
    building.newidfobject('ZoneList', Name='Both zones', Zone_1_Name='Block1:Zone2', Zone_2_Name='BLOCK1:ZONE1')
    building.newidfobject(
        tcz.THERMAL_COMFORT_THERMOSTAT, Name='Comfort of both', Zone_or_ZoneList_Name='both zones',
        Thermal_Comfort_Control_Type_Schedule_Name='Block1:Zone1 comfort control type',
        Thermal_Comfort_Control_1_Object_Type='ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint',
        Thermal_Comfort_Control_1_Name='Block1:Zone1 own Fanger')
    mismatches, lines = verification._hvac_off_mismatches(building, outputs(), 1e-3)
    assert len(mismatches) == 30 and "thermostat 'Comfort of both' controls the zone" in mismatches[0]['description']

    # Without that thermostat, the same outputs pass, as before: the two schedules, in the 30 timesteps
    for thermostat in list(building.idfobjects[tcz.THERMAL_COMFORT_THERMOSTAT]):
        building.removeidfobject(thermostat)
    mismatches, lines = verification._hvac_off_mismatches(building, outputs(), 1e-3)
    assert mismatches == []
    assert [line.split('): ')[1] for line in setpoints(lines)] == ['0 mismatch(es) in 30 timesteps'] * 2


def test_check_2_does_not_pass_the_rule_in_a_zone_with_a_fanger_thermostat(tmp_path):
    # The rule gives 100 and -100 °C to the schedules of the setpoints of a zone while its windows are open, and a
    # thermal comfort thermostat goes on cooling (a model written by hand, or by accim before 2026-12-26)
    from accim.sim.people import add_thermal_comfort_model
    from accim.utils import verification

    from .test_verification import _add_accis as add_accis
    from .test_verification import _frame, _timestamps
    from .test_verification_hvac_off import ARGUMENTS

    building = add_accis(tmp_path, 'timestep', {'Block1:Zone1': {CONTROL: 'rule'}}, **ARGUMENTS)
    zone = ZONES[0]
    components = _window_components(building, zone)
    timestamps = _timestamps(begin='07/01', days=1)
    opened = np.zeros(len(timestamps))
    opened[20:65] = 1.0
    data = {'Timestep': _frame(timestamps, {(component, 'AFN Surface Venting Window or Door Opening Factor', ''):
                                            opened for component in components})}
    # With the thermostat of the ACCIS, nothing of it to say
    mismatches, lines = verification._hvac_off_mismatches(building, data, 1e-3)
    assert mismatches == [] and not any('does not follow' in line for line in lines)
    _give_own_thermal_comfort_thermostats(building, zones=('Block1:Zone1',))
    add_thermal_comfort_model(building, 'Fanger', verbose=False)
    mismatches, lines = verification._hvac_off_mismatches(building, data, 1e-3)
    assert {row['check'] for row in mismatches} == {'Check2_NoSetpoints'}
    assert {row['zone_or_window'] for row in mismatches} == {zone} and len(mismatches) % 45 == 0 < len(mismatches)
    assert all('does not follow' in row['description'] for row in mismatches), mismatches[0]


def _needs_energyplus():
    from .test_verification import EPW, _energyplus

    return pytest.mark.skipif(_energyplus() is None or not EPW.exists(),
                              reason='needs EnergyPlus 25.1 and the sample files of the repository')


@_needs_energyplus()
def test_check_2_of_a_zone_with_a_fanger_thermostat_in_energyplus(tmp_path, capsys):
    # Three days of February in Seville of that model (those of the test of the check of the option, in which the
    # windows of the zone open): the schedules of its setpoint temperatures have -100 and 100 °C in every timestep
    # with a window open, as the option gives them, and its thermostat has other setpoints in all of them, those of
    # the PMV, with which its coils work in most. Until 2026-12-26 Check2_NoSetpoints had no mismatch here
    from accim.utils import verification

    from .test_verification import _energyplus, _run_energyplus

    building = _zone_with_the_option_and_a_fanger_thermostat(tmp_path, output_type='detailed')
    thermostat = ('Zone Thermostat Heating Setpoint Temperature', 'Zone Thermostat Cooling Setpoint Temperature')
    for variable in thermostat:
        building.newidfobject('Output:Variable', Key_Value='*', Variable_Name=variable, Reporting_Frequency='Timestep')
    eso, model = _run_energyplus(tmp_path, building, (2, 26), (2, 28))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        result = verification.verify_accim_simulation(str(eso), str(model), eplus_install_dir=str(_energyplus()))
    printed = capsys.readouterr().out
    zone = ZONES[0]
    assert set(result['zone_or_window']) == {zone}
    assert set(result['check']) == {'Check2_NoSetpoints', 'Check2_CoilsOff'}
    setpoints = result[result['check'] == 'Check2_NoSetpoints']
    coils = result[result['check'] == 'Check2_CoilsOff']
    assert len(setpoints) > 20 and len(coils) > 10
    assert (f"'{zone}' Check2_NoSetpoints (its thermostat while one of its windows has an opening: the thermal "
            f"comfort (Fanger) thermostat 'Block1:Zone1 own comfort control' controls the zone") in printed
    assert f': {len(setpoints)} mismatch(es) in {len(setpoints)} timesteps' in printed
    # What the outputs have in those timesteps: the schedules, and the setpoints of the thermostat of the zone
    frame = verification.read_eso_using_readvarseso(eso_file_path=str(eso), eplus_install_dir=str(_energyplus()),
                                                    only_run_period=True, cleanup=False)['data']['Timestep']
    outputs = verification._Outputs(frame)
    rows = [outputs.timestamps.index(timestep) for timestep in setpoints['timestep']]
    assert len(set(rows)) == len(rows)
    assert set(outputs.get(f'AHST_Sch_{zone}', 'Schedule Value')[rows]) == {-100.0}
    assert set(outputs.get(f'ACST_Sch_{zone}', 'Schedule Value')[rows]) == {100.0}
    heating, cooling = (outputs.get('Block1:Zone1', variable)[rows] for variable in thermostat)
    assert heating.min() > 10 and cooling.max() < 35 and (cooling - heating).min() > 0
    # ... and the other zone, without the option and with the thermostat of the ACCIS, has nothing to report
    assert not any(ZONES[1] in line and 'Check2_NoSetpoints' in line for line in printed.splitlines())
