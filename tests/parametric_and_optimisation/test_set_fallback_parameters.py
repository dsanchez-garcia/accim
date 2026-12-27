"""Tests for the fallback of the EMS of the setpoints of the SET in the parametric module (since 2026-12-10): the
models of the parameters type ``'set setpoints'`` prepared with ``ems_fallback`` in ``setpoints_arguments``
(:func:`accim.sim.comfort_hooks.apply_set_setpoints`, with the hook that reads the occupants from the People objects),
as those of comfort standard 24 (``tests/parametric_and_optimisation/test_set_setpoints_parameters.py``).

Their zones need no hook, so BESOS simulates them with EnergyPlus alone, as the models of the other parameters types:
the modifiers of the parameters write the programs of the feedback again, and the patch of BESOS checks the pair of
setpoints of the SET that the model keeps, which no hook does. The last test simulates the sample model with
EnergyPlus 25.1.
"""
import copy
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip('besos')

from accim.parametric_and_optimisation import parameters, params_dicts, patches, set_setpoints  # noqa: E402
from accim.parametric_and_optimisation.funcs_for_besos import param_set  # noqa: E402
from accim.sim import comfort_hooks as ch  # noqa: E402
from accim.sim.ems.hook_arguments import hook_arguments, hook_arguments_of_file  # noqa: E402

from .test_set_setpoints_parameters import (  # noqa: E402, F401
    FEEDBACK,
    HOOK_ZONE,
    METERS,
    ZONES,
    _accis_model,
    _empty_simulation,
    _pythermalcomfort,
    _run,
    _sample_model,
    _simulation,
    besos_runs,
    needs_energyplus,
    needs_idd,
)

#: The arguments of the models with the fallback: the hook that reads the occupants from the People objects
FALLBACK_ARGUMENTS = {'set_cooling_setpoint': 27, 'set_heating_setpoint': 21, 'method': 'bisection',
                      'tr_mode': 'zone', 'ems_fallback': True}


def _feedback(building, zone=ZONES[0]):
    return [str(line).strip() for line in
            building.getobject('EnergyManagementSystem:Program', f'SetSETFeedback_{zone}').fieldvalues[2:]]


def _kept(heating, cooling, kind=1):
    """The text of the EMS program with the arguments that a model keeps."""
    setpoints = ('' if heating is None else f'    set HookArg_set_heating_setpoint = {heating},\n'
                                            f'    set HookArg_set_cooling_setpoint = {cooling},\n')
    return (f'EnergyManagementSystem:Program,\n    HookArguments,  !- Name\n    set HookArg_kind = {kind},\n'
            f'{setpoints}    set HookArg_ems_fallback = 1;\n\n')


def test_the_parameters_of_the_fallback_are_those_of_the_setpoints_of_the_set_too():
    for name, modifier, cls in (('ems_relaxation', param_set.modify_ems_relaxation, parameters.EmsRelaxation),
                                ('ems_slope', param_set.modify_ems_slope, parameters.EmsSlope)):
        assert params_dicts.set_setpoints_params[name] is modifier is params_dicts.sun2026_setpoints_params[name]
        assert params_dicts.all_params[name] is modifier and cls().name == name
    names = list(params_dicts.set_setpoints_params)
    # After the parameters of the occupants of the hook, before those of the schedules of the People objects
    assert names[names.index('set_air_speed_heating') + 1:names.index('clothing_insulation')] == [
        'ems_relaxation', 'ems_slope']
    simulation = _empty_simulation('set setpoints')
    assert simulation.get_available_parameters() == names == parameters.get_available_params_set_setpoints()
    # The parameters of all the parameters types are the same ones (with the five of the trial and lock of mixed
    # mode since 2026-12-23, that of mixed_mode_control since 2026-12-27, and that of the HVAC system off with the
    # windows open and the twelve of the mixed mode of the setpoints based on the PMV, of 'apmv setpoints' and 'epmv
    # setpoints', since 2026-12-24)
    assert len(params_dicts.set_setpoints_params) == 44 and len(params_dicts.all_params) == 98


@needs_idd
def test_the_simulations_prepare_the_models_with_the_fallback_of_the_set(tmp_path, monkeypatch):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    assert set_setpoints.check_setpoints_arguments('set setpoints', dict(FALLBACK_ARGUMENTS, ems_slope=0.8)) == dict(
        FALLBACK_ARGUMENTS, ems_slope=0.8)
    # A model without the ACCIS gets it, and then the setpoints with the feedback: its zones need no hook
    building = _sample_model(tmp_path / 'a')
    simulation = _simulation([building], 'set setpoints', setpoints_arguments=dict(FALLBACK_ARGUMENTS, ems_slope=0.8))
    kept = hook_arguments(building)
    assert (kept['kind'], kept['method'], kept['tr_mode'], kept['ems_fallback'], kept['ems_relaxation'],
            kept['ems_slope']) == (1, 2, 2, 1, 0.5, 0.8)
    # (after the two lines of the outputs of the setpoints of the SET, since 2026-12-23)
    assert _feedback(building)[1:3] == ['set SET_H_SP_Block1_Zone1 = 21.0', 'set SET_C_SP_Block1_Zone1 = 27.0']
    assert '(27.0-SET_Pierce_Block1_Zone1)/0.8' in _feedback(building)[5]
    assert not set_setpoints.needs_hook_backend(building)
    assert set_setpoints.check_hook_backend(simulation.buildings) == []
    # The same model without the fallback needs it
    building = _sample_model(tmp_path / 'b')
    arguments = {name: value for name, value in FALLBACK_ARGUMENTS.items() if name != 'ems_fallback'}
    simulation = _simulation([building], 'set setpoints', setpoints_arguments=arguments)
    assert set_setpoints.needs_hook_backend(building)
    assert set_setpoints.check_hook_backend(simulation.buildings) == [1]
    # The errors of the function that prepares the models are those of the constructor: the fallback is for the hook
    # that reads the occupants from the People objects
    building = _sample_model(tmp_path / 'c')
    with pytest.raises(ValueError, match="it needs the hook that reads them .*not met=1.1, method='table', "
                                         "tr_mode='equal_air'"):
        _simulation([building], 'set setpoints',
                    setpoints_arguments={'set_cooling_setpoint': 27, 'set_heating_setpoint': 21, 'met': 1.1,
                                         'ems_fallback': True})
    with pytest.raises(ValueError, match='give them with ems_fallback=True'):
        _simulation([_sample_model(tmp_path / 'd')], 'set setpoints',
                    setpoints_arguments=dict(arguments, ems_slope=0.8))


@needs_idd
def test_set_parameters_tries_the_parameters_of_the_fallback_of_the_set(tmp_path, monkeypatch):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    building = _accis_model(tmp_path / 'fallback')
    simulation = _simulation([building], 'set setpoints', bypass_add_accis=True,
                             setpoints_arguments=dict(FALLBACK_ARGUMENTS))
    kept = hook_arguments(building)
    programs = {zone: _feedback(building, zone) for zone in ZONES}
    # Its setpoints, by themselves or by their midpoint and band, the parameters of the feedback, and the schedules of
    # the People objects, from which its hook and the Pierce model of EnergyPlus read the occupants
    for accis_params_dict in ({'set_cooling_setpoint': (25, 28), 'ems_relaxation': (0.2, 1.0), 'ems_slope': (0.5, 2.0)},
                              {'set_midpoint': (23, 25), 'set_band': (4, 8), 'clothing_insulation': (0.5, 0.7),
                               'air_velocity_cooling_season': (0.1, 0.8), 'heating_setpoint_minimum': (16, 18)},
                              {'set_heating_setpoint': [19, 21], 'ems_slope': [0.8, 1.0]}):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            simulation.set_parameters(accis_params_dict=accis_params_dict)
    # The parameters are tried in a copy: the model does not change
    assert hook_arguments(building) == kept and {zone: _feedback(building, zone) for zone in ZONES} == programs
    for accis_params_dict, message in (
            ({'ems_relaxation': (0.2, 1.5)}, 'The parameter ems_relaxation cannot take the value 1.5'),
            ({'ems_slope': [0, 1]}, 'The parameter ems_slope cannot take the value 0.0 .*ems_slope must be greater '
                                    'than 0'),
            ({'set_air_speed_heating': [0.1, 0.3]}, 'The parameter set_air_speed_heating cannot take the value 0.1 '
                                                    '.*it cannot take air_speed_heating'),
            ({'set_met': [1.0, 1.2]}, 'The parameter set_met cannot take the value 1.0 .*whether the hook reads it '
                                      'from the People objects cannot be changed'),
            # One setpoint of the pair alone is tried against the other one, which the model keeps
            ({'set_heating_setpoint': [20, 28]}, r'The parameter set_heating_setpoint cannot take the value 28.0 '
                                                 r'.*set_heating_setpoint \(28.0\) must be lower than '
                                                 r'set_cooling_setpoint \(27\)'),
            ({'tsv_limit': [0.5, 0.7]}, 'not allowed in parameters_type set setpoints')):
        with pytest.raises(ValueError, match=message):
            simulation.set_parameters(accis_params_dict=accis_params_dict)
    assert hook_arguments(building) == kept
    # With both as parameters, the setpoints of the SET that cross each other are found in the plan of the
    # simulations, as those of the models with a hook (and, in the optimisations, by the patch of BESOS:
    # test_besos_checks_the_setpoints_that_the_models_with_the_fallback_keep)
    with pytest.warns(UserWarning, match='overlap: the heating setpoint of the SET must be lower than the cooling one'):
        simulation.set_parameters(accis_params_dict={'set_heating_setpoint': [20, 26],
                                                     'set_cooling_setpoint': [25, 28]})
    plan = pd.DataFrame({'set_heating_setpoint': [20.0, 26.0, 26.0], 'set_cooling_setpoint': [25.0, 25.0, 28.0]})
    with pytest.raises(ValueError, match='1 of the 3 rows of the plan have a heating setpoint of the SET that is not '
                                         'lower than the cooling one'):
        set_setpoints.check_plan(plan, [building])
    assert set_setpoints.check_plan(plan.iloc[[0, 2]], [building]) is None
    assert hook_arguments(building) == kept
    # The models of the SET without the fallback do not take its parameters
    plain = _accis_model(tmp_path / 'plain')
    simulation = _simulation([plain], 'set setpoints', bypass_add_accis=True,
                             setpoints_arguments={name: value for name, value in FALLBACK_ARGUMENTS.items()
                                                  if name != 'ems_fallback'})
    for name in ('ems_relaxation', 'ems_slope'):
        with pytest.raises(ValueError, match=f'{name} is an argument of the fallback of the EMS, which this model '
                                             f'has not'):
            simulation.set_parameters(accis_params_dict={name: [0.5, 1.0]})


@needs_idd
def test_the_modifiers_write_the_feedback_of_the_set_again(tmp_path, monkeypatch):
    _pythermalcomfort()
    monkeypatch.chdir(tmp_path)
    building = _accis_model(tmp_path / 'fallback')
    ch.apply_set_setpoints(building, **FALLBACK_ARGUMENTS)
    program = _feedback(building)
    assert program[1:3] == ['set SET_H_SP_Block1_Zone1 = 21.0', 'set SET_C_SP_Block1_Zone1 = 27.0']
    assert program[4:6] == ['set EstimateAHST = Block1_Zone1_OpT+(21.0-SET_Pierce_Block1_Zone1)/1.0',
                            'set EstimateACST = Block1_Zone1_OpT+(27.0-SET_Pierce_Block1_Zone1)/1.0']
    # The parameters of BESOS write their values with the modifiers (the numbers of numpy of the plans too), and the
    # programs of the feedback with them, so EnergyPlus alone simulates the model with them
    for name, value, kept_name in (('set_cooling_setpoint', np.float64(28.5), 'set_cooling_setpoint'),
                                   ('set_heating_setpoint', 19, 'set_heating_setpoint'),
                                   ('ems_relaxation', np.float32(0.75), 'ems_relaxation'),
                                   ('ems_slope', np.float64(0.8), 'ems_slope')):
        parameters.accis_parameter(name, [float(value)]).selector.set(building, value)
        kept = hook_arguments(building)[kept_name]
        assert kept == pytest.approx(float(value)) and type(kept) in (int, float), name
    changed = _feedback(building)
    assert changed[1:3] == ['set SET_H_SP_Block1_Zone1 = 19.0', 'set SET_C_SP_Block1_Zone1 = 28.5']
    assert changed[4:6] == ['set EstimateAHST = Block1_Zone1_OpT+(19.0-SET_Pierce_Block1_Zone1)/0.8',
                            'set EstimateACST = Block1_Zone1_OpT+(28.5-SET_Pierce_Block1_Zone1)/0.8']
    assert 'set HookAHST_Block1_Zone1 = HookAHST_Block1_Zone1+0.75*(EstimateAHST-HookAHST_Block1_Zone1)' in changed
    # By their midpoint and the width of their band, in either order
    param_set.modify_set_band(building, 5)
    param_set.modify_set_midpoint(building, np.float64(24.5))
    assert _feedback(building)[4:6] == ['set EstimateAHST = Block1_Zone1_OpT+(22.0-SET_Pierce_Block1_Zone1)/0.8',
                                        'set EstimateACST = Block1_Zone1_OpT+(27.0-SET_Pierce_Block1_Zone1)/0.8']
    # The wrappers of accim.parametric_and_optimisation.parameters
    parameters.EmsSlope().modify(building, 1.2)
    parameters.EmsRelaxation().modify(building, 0.5)
    assert (hook_arguments(building)['ems_slope'], hook_arguments(building)['ems_relaxation']) == (1.2, 0.5)
    # One at a time, the setpoints can cross each other on the way, also in the programs of the feedback: the hook
    # checks them when it is made, and the patch of BESOS before EnergyPlus alone simulates the model
    param_set.modify_set_heating_setpoint(building, 30)
    assert _feedback(building)[4] == 'set EstimateAHST = Block1_Zone1_OpT+(30.0-SET_Pierce_Block1_Zone1)/1.2'
    assert _feedback(building)[1] == 'set SET_H_SP_Block1_Zone1 = 30.0'
    with pytest.raises(ValueError, match='must be lower'):
        ch.hook_from_model(building)
    building.saveas(str(tmp_path / 'crossed.idf'))
    with pytest.raises(ValueError, match=r'set_heating_setpoint \(30\) must be lower than set_cooling_setpoint \(27\)'):
        patches._check_feedback_setpoints(tmp_path / 'crossed.idf')
    param_set.modify_set_cooling_setpoint(building, 32)
    assert ch.hook_from_model(building).set_cooling_setpoint == 32
    building.saveas(str(tmp_path / 'in.idf'))
    assert patches._check_feedback_setpoints(tmp_path / 'in.idf') is None
    # The schedules of the People objects, which the hook and the Pierce model of EnergyPlus read: the feedback still
    # reads the SET of the People object of each zone
    sensors = {str(sensor.Name): str(sensor.OutputVariable_or_OutputMeter_Index_Key_Name)
               for sensor in building.idfobjects['EnergyManagementSystem:Sensor']
               if str(sensor.Name).startswith('SET_Pierce_')}
    parameters.accis_parameter('clothing_insulation', [0.7]).selector.set(building, 0.7)
    assert {str(sensor.Name): str(sensor.OutputVariable_or_OutputMeter_Index_Key_Name)
            for sensor in building.idfobjects['EnergyManagementSystem:Sensor']
            if str(sensor.Name).startswith('SET_Pierce_')} == sensors
    assert sorted(sensors) == [f'SET_Pierce_{zone}' for zone in ZONES]
    assert _feedback(building)[4:6] == ['set EstimateAHST = Block1_Zone1_OpT+(30.0-SET_Pierce_Block1_Zone1)/1.2',
                                        'set EstimateACST = Block1_Zone1_OpT+(32.0-SET_Pierce_Block1_Zone1)/1.2']
    # A copy of the model (those of the processes of the simulations) keeps the feedback and its arguments
    other = copy.deepcopy(building)
    assert _feedback(other) == _feedback(building) and hook_arguments(other) == hook_arguments(building)


def test_besos_checks_the_setpoints_that_the_models_with_the_fallback_keep(tmp_path, besos_runs):
    import besos.eplus_funcs as eplus_funcs

    paths = {}
    for name, text in (('valid', HOOK_ZONE + _kept(21, 27) + FEEDBACK),
                       ('crossed', HOOK_ZONE + _kept(30, 26.5) + FEEDBACK),
                       ('equal', HOOK_ZONE + _kept(25, 25) + FEEDBACK),
                       # Comfort standard 24 keeps no setpoints of the SET (those of its band)
                       ('sun2026', HOOK_ZONE + _kept(None, None, kind=2) + FEEDBACK),
                       # Without the feedback, the zone needs the hook, which checks its own setpoints
                       ('hook', HOOK_ZONE + _kept(30, 26.5)),
                       ('plain', 'Version,25.1;\n')):
        paths[name] = tmp_path / name / 'in.idf'
        paths[name].parent.mkdir()
        paths[name].write_text(text, encoding='utf-8')
    for name in ('valid', 'sun2026', 'hook', 'plain'):
        assert patches._check_feedback_setpoints(paths[name]) is None
    assert patches._check_feedback_setpoints(tmp_path / 'crossed' / 'in.epJSON') is None
    for name, pair in (('crossed', r'\(30\) must be lower than set_cooling_setpoint \(26.5\)'),
                       ('equal', r'\(25\) must be lower than set_cooling_setpoint \(25\)')):
        with pytest.raises(ValueError, match=f'set_heating_setpoint {pair}: the model keeps them so, with the '
                                             f'fallback of the EMS'):
            patches._check_feedback_setpoints(paths[name])
        # EnergyPlus alone does not simulate it: the hook of the models without the fallback would have refused them
        with pytest.raises(ValueError, match=f'set_heating_setpoint {pair}'):
            eplus_funcs.run_energyplus(paths[name], out_dir=tmp_path / 'out', epw='site.epw')
    assert besos_runs['besos'] == [] and besos_runs['hook'] == []
    # The models with the fallback whose setpoints do not cross each other, as the models without a hook
    for name in ('valid', 'sun2026', 'plain'):
        eplus_funcs.run_energyplus(paths[name], out_dir=tmp_path / 'out', epw='site.epw')
    assert [call[0] for call in besos_runs['besos']] == [str(paths[name]) for name in ('valid', 'sun2026', 'plain')]
    assert besos_runs['hook'] == []
    # The model without the fallback goes to its hook, which is made in the process of its simulation
    eplus_funcs.run_energyplus(paths['hook'], out_dir=tmp_path / 'out', epw='site.epw')
    assert [call[0] for call in besos_runs['hook']] == [str(paths['hook'])] and len(besos_runs['besos']) == 3
    # The simulations whose results are not read (the test simulation of the available outputs) run as before
    with patches._without_setpoint_hooks():
        eplus_funcs.run_energyplus(paths['crossed'], out_dir=tmp_path / 'out', epw='site.epw')
    assert besos_runs['besos'][-1][0] == str(paths['crossed'])


@needs_energyplus
def test_a_parametric_simulation_of_the_set_with_the_fallback_of_the_ems(tmp_path, monkeypatch, capfd):
    _pythermalcomfort()
    from accim.sim.energyplus_api import model_hooks

    monkeypatch.chdir(tmp_path)
    building = _sample_model(tmp_path / 'model', days=1)
    simulation = _simulation([building], 'set setpoints', setpoints_arguments=dict(FALLBACK_ARGUMENTS))

    def not_called(*args, **kwargs):
        raise AssertionError('The models with the fallback of the EMS need no hook')

    monkeypatch.setattr(model_hooks, 'run_kept_hook_simulation', not_called)
    results = _run(simulation, {'set_cooling_setpoint': [25, 28]}, tmp_path / 'results')
    # EnergyPlus alone simulates them, as the models of the other parameters types
    assert 'Running EnergyPlus with its Python API' not in capfd.readouterr().out
    assert results['set_cooling_setpoint'].tolist() == [25, 28]
    assert results[METERS].notna().all().all() and (results['Heating:Electricity'] == 0).all()
    # The cooling setpoint of the SET of 28 °C needs less energy than that of 25 °C
    low, high = results['Cooling:Electricity']
    assert 0 < high < 0.9 * low
    for value, folder in zip((25, 28), results['output_dir']):
        # The model simulated keeps the value of the parameter, and its feedback has it
        kept = hook_arguments_of_file(Path(folder) / 'in.idf')
        assert (kept['set_cooling_setpoint'], kept['set_heating_setpoint'], kept['ems_fallback']) == (value, 21, 1)
        text = (Path(folder) / 'in.idf').read_text(encoding='latin-1')
        assert f'({float(value)!r}-SET_Pierce_Block1_Zone1)/1.0' in text
