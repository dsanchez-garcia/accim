"""Tests of the ACCIS that a model already has when accim adds it again (:mod:`accim.sim.ems.previous_accis`, decided
by delegation of the author on 2026-12-26).

``AddAccis`` can get one of its own output IDFs (renamed without its '['). The EMS programs that the model has are not
written again, so until that day the options of the earlier call stayed in the output IDFs without their inputs if the
new call did not give them (with ``mixed_mode_control``, ``hvac_off_with_windows_open`` or the limiter of the drift of
the setpoints, EnergyPlus stopped: "EMS variable not initialized"), and the programs of another script type stayed too:
EnergyPlus ran that model without a word, with other results. Now the output IDFs are those of the model without the
ACCIS, or the model is left out with the reason.

The first tests need no model of eppy (stand-in models with the EMS programs that the module reads), so they also run
in the workflow of GitHub, without EnergyPlus."""
import collections
import re
import shutil
import subprocess
import types
import warnings

import pytest

from accim.sim.ems import previous_accis as pa

from ._mixed_mode import programs_of
from .test_comfort_hooks import EPW, IDD_25_1, SAMPLE_IDF, needs_idd

ARGUMENTS = dict(script_type='vrf_mm', supply_air_temp_input_method='temperature difference', output_type='standard',
                 output_frequencies=['timestep'], keep_existing_outputs=False, energyplus_version='25.1',
                 setpoint_type='temperature', comfort_standard=[1], category=[2], comfort_mode=[3], hvac_mode=[2],
                 ventilation_control=[2], confirm=True, verbose=False)
AIR_CONDITIONED = dict(script_type='vrf_ac', hvac_mode=[0], ventilation_control=[0])
LEFT_OUT = 'No output IDFs are generated from it.'


# ----------------------------------------------------------------------------------------------------------
# Without a model of eppy
# ----------------------------------------------------------------------------------------------------------

def _stand_in(*programs):
    """A model with EMS programs: their names, or (name, lines)."""
    objects = collections.defaultdict(list)
    for program in programs:
        name, *lines = (program,) if isinstance(program, str) else program
        objects['EnergyManagementSystem:Program'].append(
            types.SimpleNamespace(Name=name, fieldvalues=['EnergyManagementSystem:Program', name, *lines]))
    return types.SimpleNamespace(idfobjects=objects)


COIL = 'if (Z1_CoolCoil == 0) && (Z1_HeatCoil == 0)'
LOAD = 'if Z1_LoadToSetpoint == 0'
MODELS = {
    pa.AIR_CONDITIONED: _stand_in('SetInputData_Z1', ('ApplyAST_Z1', 'set ACST_Act_Z1 = ACST'), 'SetAST'),
    pa.MIXED_MODE_VRF: _stand_in('SetInputData_Z1', 'SetVST', ('ApplyAST_Z1', COIL)),
    pa.MIXED_MODE_EXISTING_HVAC: _stand_in('SETINPUTDATA_Z1', 'setvst', ('APPLYAST_Z1', LOAD)),
}


def test_the_kind_of_accis_of_a_model():
    assert pa.accis_kind(_stand_in()) is None
    # The programs of the user's own EMS code are not those of accim
    assert pa.accis_kind(_stand_in('My program', 'SetVST', 'ApplyAST_Z1')) is None
    for kind, model in MODELS.items():
        assert pa.accis_kind(model) == kind
    # accim 0.x had one program for all the zones; a model of this version has those of its zones
    assert pa.accis_kind(_stand_in('SetInputData', 'SetVST', 'ApplyAST_Z1')) == pa.EARLIER_VERSION
    assert pa.accis_kind(_stand_in('SetInputData', 'SetInputData_Z1')) == pa.AIR_CONDITIONED
    # The program of the first zone that has it tells the two kinds of mixed mode
    assert pa.accis_kind(_stand_in('SetInputData_Z1', 'SetInputData_Z2', 'SetVST', ('ApplyAST_Z2', LOAD))) \
        == pa.MIXED_MODE_EXISTING_HVAC


def test_the_script_types_of_each_kind():
    accepted = {pa.AIR_CONDITIONED: {'vrf_ac', 'ex_ac'}, pa.MIXED_MODE_VRF: {'vrf_mm'},
                pa.MIXED_MODE_EXISTING_HVAC: {'ex_mm'}}
    for kind, model in MODELS.items():
        for script_type in ('vrf_ac', 'ex_ac', 'vrf_mm', 'ex_mm'):
            for new_arguments in (False, True):
                if script_type in accepted[kind]:
                    assert pa.check_previous_accis(model, script_type, new_arguments=new_arguments) == kind
                    continue
                with pytest.raises(ValueError) as raised:
                    pa.check_previous_accis(model, script_type, new_arguments=new_arguments)
                message = str(raised.value)
                assert f'already has the ACCIS of {kind} (script_type ' in message
                assert f'script_type={script_type!r}' in message
                # The script types to give instead
                assert message.endswith(
                    f"or give {' or '.join(repr(name) for name in pa.SCRIPT_TYPES[kind])}.")
    # A model without the ACCIS is that of any call
    for script_type in ('vrf_ac', 'ex_mm'):
        assert pa.check_previous_accis(_stand_in('My program'), script_type, new_arguments=True) is None


def test_the_accis_of_accim_1_0_and_1_1_is_that_of_an_earlier_version():
    # Its programs halved the floor area and the air volume of each zone, and stay in the model: the outputs per floor
    # area and the air changes of the new call were twice those of the model without it (the review of 2026-12-26)
    geometry = ('SetGeoVar_Z1', 'set ZoneFloorArea_Z1 = ZFA_Z1{0}', 'set ZoneAirVolume_Z1 = ZAV_Z1{0}')

    def model(half):
        return _stand_in('SetInputData_Z1', 'SetVST', ('ApplyAST_Z1', COIL), [line.format(half) for line in geometry])

    assert pa.accis_kind(model('')) == pa.MIXED_MODE_VRF
    assert pa.accis_kind(model('/2')) == pa.accis_kind(model(' / 2')) == pa.EARLIER_VERSION
    for script_type in ('vrf_mm', 'ex_ac'):
        with pytest.raises(ValueError, match='the ACCIS of an earlier version of accim'):
            pa.check_previous_accis(model('/2'), script_type)


def test_an_earlier_version_and_a_hook():
    for script_type in ('vrf_ac', 'ex_mm'):
        with pytest.raises(ValueError, match='the ACCIS of an earlier version of accim'):
            pa.check_previous_accis(_stand_in('SetInputData', 'SetVST'), script_type)
    hook = _stand_in('SetInputData_Z1', ('ApplyHookSetpoints_Z1', 'set ACST = HookACST_Z1'))
    # add_accis_to_idf keeps the programs that the model has, with the hook (and the thermal comfort models that its
    # sensors read: accim.sim.people.set_comfort_models); AddAccis would write the arguments of a comfort standard
    # that the hook replaces
    assert pa.check_previous_accis(hook, 'vrf_ac') == pa.AIR_CONDITIONED
    with pytest.raises(ValueError, match=r"the setpoints of a hook .* in the zones \['Z1'\]"):
        pa.check_previous_accis(hook, 'vrf_ac', new_arguments=True)


# ----------------------------------------------------------------------------------------------------------
# AddAccis on its own output IDFs
# ----------------------------------------------------------------------------------------------------------

def _add(folder, monkeypatch, *sources, **given):
    """AddAccis in ``folder``, on copies of ``sources`` (model.idf, model_2.idf...): its output IDFs by the names of
    their models, and its warnings."""
    from accim.sim.accis import AddAccis

    folder.mkdir()
    names = ['model', *(f'model_{number}' for number in range(2, len(sources) + 1))]
    for name, source in zip(names, sources):
        shutil.copy(source, folder / f'{name}.idf')
    monkeypatch.chdir(folder)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        AddAccis(**{**ARGUMENTS, **given})
    outputs = {name: sorted(folder.glob(f'{name}[[]*.idf')) for name in names}
    return outputs, [str(warning.message) for warning in caught
                     if not issubclass(warning.category, ResourceWarning)]


def _objects(path):
    """The objects of an IDF, by type and name, with their values as text (without the empty ones at their end)."""
    from accim.sim.accis import load_idf

    found = collections.defaultdict(list)
    for object_type, objects in load_idf(path).idfobjects.items():
        for obj in objects:
            values = [str(value).strip() for value in obj.fieldvalues[1:]]
            while values and not values[-1]:
                values.pop()
            found[(object_type.upper(), values[0].upper() if values else '')].append(tuple(values))
    return {key: sorted(values) for key, values in found.items()}


def _new(first, second):
    """The objects of the first model that the second one has not, and those of the second that the first has not."""
    return ({key for key in first if first[key] != second.get(key)},
            {key for key in second if second[key] != first.get(key)})


@pytest.fixture(scope='module')
def direct(tmp_path_factory):
    """The output IDF of the sample model without the ACCIS, with the arguments of ``ARGUMENTS``."""
    with pytest.MonkeyPatch.context() as monkeypatch:
        outputs, _ = _add(tmp_path_factory.mktemp('previous') / 'direct', monkeypatch, SAMPLE_IDF)
    [path] = outputs['model']
    return path


OPTIONS = {
    'none': {},
    'rule': dict(mixed_mode_control='rule'),
    'hvac_off': dict(hvac_off_with_windows_open=True),
    'both': dict(mixed_mode_control='rule', hvac_off_with_windows_open=True),
    'a zone': dict(zone_arguments={'Block1:Zone1': {'mixed_mode_control': 'rule', 'category': 3},
                                   'Block1:Zone2': {'hvac_off_with_windows_open': True}}),
    'drift': dict(drift_mode='rate', heating_setpoint_minimum=18),
    'hours': dict(report_hours_below=[18], report_long_term_discomfort=True),
    'averages': dict(add_building_averages=True, output_type='detailed'),
}


@needs_idd
@pytest.mark.parametrize('options', list(OPTIONS))
def test_the_options_of_an_earlier_call_go(options, direct, tmp_path, monkeypatch):
    first, _ = _add(tmp_path / 'first', monkeypatch, SAMPLE_IDF, **OPTIONS[options])
    again, messages = _add(tmp_path / 'again', monkeypatch, *first['model'])
    [path] = again['model']
    # The output IDF is that of the model without the ACCIS, but for the EMS sensors of the outputs that only the
    # averages of the building read
    left, missing = _new(_objects(path), _objects(direct))
    assert not missing
    sensors = {('ENERGYMANAGEMENTSYSTEM:SENSOR', f'BLOCK1_ZONE{zone}_{name}') for zone in (1, 2)
               for name in ('INFACR', 'VENTACR')}
    assert left == (sensors if options == 'averages' else set())
    # The EMS actuators of the windows are those of the ACCIS, not others of the model that give their opening too
    assert not [message for message in messages if 'EMS actuators' in message]


@needs_idd
def test_the_weather_file_of_an_earlier_call_goes(tmp_path, monkeypatch):
    # The programs of the outdoor metric of these comfort standards begin with the daily means of the weather file of
    # the call (epw), and with PMOT without it. Those of the first call stayed, also in the study of another city (the
    # review of 2026-12-26)
    given = dict(comfort_standard=[23], category=[80])
    first, _ = _add(tmp_path / 'first', monkeypatch, SAMPLE_IDF, epw=EPW, **given)
    without, _ = _add(tmp_path / 'without', monkeypatch, SAMPLE_IDF, **given)
    assert _new(_objects(first['model'][0]), _objects(without['model'][0])) != (set(), set())
    again, _ = _add(tmp_path / 'again', monkeypatch, *first['model'], **given)
    assert _new(_objects(again['model'][0]), _objects(without['model'][0])) == (set(), set())


@needs_idd
def test_the_same_options_again(tmp_path, monkeypatch):
    # The hours below some temperatures were an error with an IDF that had them
    options = dict(mixed_mode_control='rule', hvac_off_with_windows_open=True, drift_mode='rate',
                   report_hours_below=[18], report_long_term_discomfort=True)
    first, _ = _add(tmp_path / 'first', monkeypatch, SAMPLE_IDF, **options)
    again, _ = _add(tmp_path / 'again', monkeypatch, *first['model'], **options)
    assert _new(_objects(again['model'][0]), _objects(first['model'][0])) == (set(), set())


@needs_idd
def test_the_idfs_with_another_accis_are_left_out(direct, tmp_path, monkeypatch):
    # In the same folder, those of the script type of the call and the models without the ACCIS go on
    outputs, messages = _add(tmp_path / 'ac', monkeypatch, direct, SAMPLE_IDF, **AIR_CONDITIONED)
    assert not outputs['model'] and len(outputs['model_2']) == 1
    [message] = [message for message in messages if LEFT_OUT in message]
    assert message.startswith('model: The model already has the ACCIS of mixed mode with the VRF systems of accim '
                              "(script_type 'vrf_mm')")
    outputs, messages = _add(tmp_path / 'mm', monkeypatch, outputs['model_2'][0], direct)
    assert not outputs['model'] and len(outputs['model_2']) == 1
    [message] = [message for message in messages if LEFT_OUT in message]
    assert message.startswith('model: The model already has the ACCIS of full air-conditioning')


@needs_idd
def test_the_idfs_of_the_sun2026_setpoints_are_left_out(tmp_path, monkeypatch):
    given = dict(AIR_CONDITIONED, comfort_standard=[24], category=[80], comfort_mode=[1])
    first, _ = _add(tmp_path / 'first', monkeypatch, SAMPLE_IDF, **given)
    for name, arguments in (('same', given), ('another', AIR_CONDITIONED)):
        # The first of these calls raised an error that stopped the whole folder, and the second wrote the output IDF
        # with the setpoints of the SET, whatever its comfort standard was
        outputs, messages = _add(tmp_path / name, monkeypatch, *first['model'], **arguments)
        assert not outputs['model']
        [message] = [message for message in messages if LEFT_OUT in message]
        assert message.startswith('model: The model has the setpoints of a hook')


@needs_idd
def test_the_changeover_of_a_development_version_is_refused(tmp_path, monkeypatch):
    # From 2026-12-23 to 2026-12-28 (never in a published version) a zone could have a changeover from the cooling to the
    # windows, with a trial and a lock, whose inputs and programs this version does not know: it would leave the
    # programs without their inputs, and EnergyPlus would stop. The inputs of the first days, without MixedModeCtrl, and
    # those of the last ones
    import pandas as pd

    from accim.sim import apmv, comfort_hooks
    from accim.sim.accis import add_accis_to_idf, load_idf, modify_accis, units_from_table
    from accim.sim.ems.mixed_mode_control import check_parameters
    from accim.utils import verification

    # (the verification looks at the model once it has the outputs of a simulation)
    monkeypatch.setattr(verification, 'read_eso_using_readvarseso',
                        lambda **given: {'data': {'Timestep': pd.DataFrame({'Outdoor temperature': [20.0]})}})
    first, _ = _add(tmp_path / 'first', monkeypatch, SAMPLE_IDF)
    for name, own in (('first_days', ['set ChangeoverTempDiff = 2', 'set ChangeoverLockTime = 60']),
                      ('last_days', ['set MixedModeCtrl = 2', 'set ChangeoverTempDiff = 2'])):
        idf = load_idf(first['model'][0])
        program = idf.getobject('EnergyManagementSystem:Program', 'SetInputData_Block1_Zone1')
        program.obj[2:] = [str(line) for line in program.fieldvalues[2:]] + own
        before = programs_of(idf)
        for given in (dict(mixed_mode_control='default'), dict(mixed_mode_control='rule'), dict(max_wind_speed=20)):
            with pytest.raises(ValueError, match=r"zone 'Block1_Zone1' has the changeover .* of a development version"):
                modify_accis(idf, **given)
            assert programs_of(idf) == before
        # ... nor what adds the ACCIS, its VRF systems or the setpoints of a hook to it, which say that it cannot be
        # used, and not what else they would need of it (the script type of the model, or 'default')
        for function, given in ((add_accis_to_idf, dict(script_type='vrf_mm')),
                                (add_accis_to_idf, dict(script_type='vrf_ac')),
                                (add_accis_to_idf, dict(script_type='vrf_ac', setpoint_type='pmv')),
                                (apmv.add_vrf_system, dict(verbose=False)),
                                (comfort_hooks.apply_athb_setpoints, {}),
                                (comfort_hooks.apply_pmv_hook_setpoints, {}),
                                (comfort_hooks.apply_set_setpoints, dict(set_cooling_setpoint=27,
                                                                         set_heating_setpoint=22)),
                                (comfort_hooks.apply_sun2026_setpoints, {}),
                                (comfort_hooks.modify_athb_setpoints, dict(met=1.2)),
                                (comfort_hooks.modify_pmv_hook_setpoints, dict(met=1.2)),
                                (comfort_hooks.modify_set_setpoints, dict(set_cooling_setpoint=27))):
            if function is add_accis_to_idf:
                given = {'supply_air_temp_input_method': 'temperature difference', 'output_type': 'standard',
                         'output_frequencies': ['hourly'], 'keep_existing_outputs': False, 'verbose': False,
                         'setpoint_type': 'temperature', **given}
            with pytest.raises(ValueError, match=r"zone 'Block1_Zone1' has the changeover .* of a development version"):
                function(idf, **given)
            assert programs_of(idf) == before
        # ... nor a study with that model, whatever its parameters are
        for given in ({}, {'category': [1, 2]}, {'hvac_mode': [1, 2], 'ventilation_control': [0, 1]}):
            with pytest.raises(ValueError, match=r"has the changeover .* of a development version"):
                check_parameters([None, idf], given)
        with units_from_table():
            idf.saveas(str(tmp_path / f'{name}.idf'))
        # ... nor the verification of its simulation, whose checks do not know what its windows do
        with pytest.raises(ValueError, match=r"has the changeover .* of a development version"):
            verification.verify_accim_simulation('run.eso', str(tmp_path / f'{name}.idf'))
        outputs, messages = _add(tmp_path / f'again_{name}', monkeypatch, tmp_path / f'{name}.idf')
        assert not outputs['model']
        assert [message for message in messages if LEFT_OUT in message and 'development version' in message]


@needs_idd
def test_the_log_names_the_options_that_go(tmp_path, monkeypatch, capsys):
    first, _ = _add(tmp_path / 'first', monkeypatch, SAMPLE_IDF, mixed_mode_control='rule', report_hours_below=[18])
    capsys.readouterr()
    _add(tmp_path / 'again', monkeypatch, *first['model'], verbose=True)
    printed = capsys.readouterr().out
    assert 'model already has the ACCIS: its arguments are those of this call.' in printed
    assert re.findall(r'(\S+) has been taken away from it\.', printed) == ['mixed_mode_control',
                                                                          'report_hours_below']


@needs_idd
def test_the_outdoor_units_of_an_earlier_call_stay(direct, tmp_path, monkeypatch):
    from accim.sim.accis import load_idf

    outputs, messages = _add(tmp_path / 'again', monkeypatch, direct, vrf_eer=3.5)
    [message] = [message for message in messages if 'already has the outdoor units' in message]
    assert 'VRF Outdoor Unit_Block1:Zone1 (vrf_eer ' in message
    assert "(vrf_availability_schedule 'On 24/7', vrf_eer 3.5, vrf_cop 2.1) do nothing in them" in message
    units = load_idf(outputs['model'][0]).idfobjects['AirConditioner:VariableRefrigerantFlow']
    assert {float(unit.Gross_Rated_Cooling_COP) for unit in units} == {2.0}
    # With the arguments that they have, nothing to say (the numbers of the IDF are text)
    _, messages = _add(tmp_path / 'same', monkeypatch, outputs['model'][0], vrf_eer=2, vrf_cop=2.1,
                       vrf_availability_schedule='ON 24/7')
    assert not [message for message in messages if 'already has the outdoor units' in message]


@needs_idd
def test_the_actuators_of_the_user_are_still_warned_of(direct, tmp_path, monkeypatch):
    from accim.sim.accis import load_idf, units_from_table

    idf = load_idf(direct)
    [window, *_] = [str(obj.Actuated_Component_Unique_Name) for obj in idf.idfobjects['EnergyManagementSystem:Actuator']
                    if str(obj.Name).endswith('_VentOpenFact')]
    idf.newidfobject('EnergyManagementSystem:Actuator', Name='MyOpening', Actuated_Component_Unique_Name=window,
                     Actuated_Component_Type='AirFlow Network Window/Door Opening',
                     Actuated_Component_Control_Type='Venting Opening Factor')
    with units_from_table():
        idf.saveas(str(tmp_path / 'mine.idf'))
    _, messages = _add(tmp_path / 'again', monkeypatch, tmp_path / 'mine.idf')
    [message] = [message for message in messages if 'EMS actuators' in message]
    # The user has added it after those of the ACCIS, and EnergyPlus gives the window the value of the last one
    assert f'MyOpening (Venting Opening Factor of {window}) undoes those of accim' in message


# ----------------------------------------------------------------------------------------------------------
# add_accis_to_idf twice
# ----------------------------------------------------------------------------------------------------------

@needs_idd
def test_add_accis_to_idf_keeps_the_arguments_and_the_options_of_the_model(tmp_path):
    from accim.sim.accis import add_accis_to_idf, load_idf, modify_accis

    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    idf = load_idf(tmp_path / 'model.idf')
    given = {key: ARGUMENTS[key] for key in ('script_type', 'supply_air_temp_input_method', 'output_type',
                                             'output_frequencies', 'keep_existing_outputs', 'setpoint_type',
                                             'verbose')}
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(idf, **given)
        modify_accis(idf, comfort_standard=2, category=80, comfort_mode=3, ventilation_control=0,
                     mixed_mode_control='rule', zone_arguments={
                         'Block1:Zone1': {'ventilation_control': 4},
                         'Block1:Zone2': {'hvac_off_with_windows_open': True}})
    before = programs_of(idf)
    assert {'InitAutoOpening', 'SetAutoOpening_Block1_Zone1', 'ApplyWindowRule_Block1_Zone1', 'InitWindowRule',
            'ApplyWindowRule_Block1_Zone2', 'ApplyHVACoff_Block1_Zone2'} <= set(before)
    # The occupants of the zones were a sum over the timesteps in the models of the development versions of accim 1.2.0
    # before 2026-12-29: the second call corrects the outputs that the model has
    outputs = idf.idfobjects['EnergyManagementSystem:OutputVariable']
    number, occupants = len(outputs), [o for o in outputs if o.Name.startswith('People Occupant Count_')]
    assert [output.Type_of_Data_in_Variable for output in occupants] == ['Averaged'] * 2
    for output in occupants:
        output.Type_of_Data_in_Variable = 'Summed'
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        add_accis_to_idf(idf, **given)
    assert len(outputs) == number
    assert [output.Type_of_Data_in_Variable for output in occupants] == ['Averaged'] * 2
    assert programs_of(idf) == before
    assert not [warning for warning in caught if 'EMS actuators' in str(warning.message)]
    # With another script type, nothing changes in the model
    objects = {key: len(value) for key, value in idf.idfobjects.items()}
    for script_type in ('vrf_ac', 'ex_ac', 'ex_mm'):
        with pytest.raises(ValueError, match='already has the ACCIS of mixed mode with the VRF systems'):
            add_accis_to_idf(idf, **dict(given, script_type=script_type))
    assert programs_of(idf) == before and {key: len(value) for key, value in idf.idfobjects.items()} == objects


# ----------------------------------------------------------------------------------------------------------
# EnergyPlus
# ----------------------------------------------------------------------------------------------------------

@needs_idd
@pytest.mark.skipif(not EPW.exists(), reason='needs the weather file of the repository')
@pytest.mark.parametrize('option', [dict(mixed_mode_control='rule'), dict(hvac_off_with_windows_open=True)],
                         ids=['rule', 'hvac_off'])
def test_energyplus_runs_the_output_idf_of_an_output_idf_with_an_option(option, tmp_path, monkeypatch):
    from accim.sim.accis import load_idf, units_from_table

    first, _ = _add(tmp_path / 'first', monkeypatch, SAMPLE_IDF, **option)
    again, _ = _add(tmp_path / 'again', monkeypatch, *first['model'])
    idf = load_idf(again['model'][0])
    period = idf.idfobjects['RunPeriod'][0]
    period.Begin_Month, period.Begin_Day_of_Month, period.End_Month, period.End_Day_of_Month = 5, 10, 5, 10
    with units_from_table():
        idf.saveas(str(tmp_path / 'run.idf'))
    executable = IDD_25_1.parent / ('energyplus.exe' if (IDD_25_1.parent / 'energyplus.exe').exists()
                                    else 'energyplus')
    done = subprocess.run([str(executable), '-w', str(EPW), '-d', str(tmp_path / 'out'), str(tmp_path / 'run.idf')],
                          capture_output=True, text=True, cwd=str(tmp_path))
    errors = (tmp_path / 'out' / 'eplusout.err').read_text(errors='replace')
    # It stopped before: "EMS variable not initialized"
    assert done.returncode == 0, errors[-3000:]
    assert 'EnergyPlus Completed Successfully' in errors
