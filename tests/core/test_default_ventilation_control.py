"""Tests of the ventilation control that accim gives when nobody gives it: the default of each HVAC mode
(:data:`accim.sim.generation.DEFAULT_VENTILATION_CONTROLS`, since 2026-12-31), which is the automatic opening of the
windows (4) in mixed mode and 0 in the others. In the output IDFs of ``AddAccis``, in the zones with their own HVAC
mode, in ``modify_accis`` and in the models that cannot have the automatic opening (EnergyPlus runs none of them: what
it does with the automatic opening is in ``test_auto_opening.py``). And the warning of the arguments of the opening
factor, which that default does not use. That of the parametric studies is in
``tests/parametric_and_optimisation/test_default_ventilation_control.py``, and those of the prompts and of the graphical
interface, in their own files."""
import builtins
import re
import shutil
import warnings

import pytest

from accim.sim.ems import auto_opening as ao
from accim.sim.ems import program_lines as pl
from accim.sim.generation import (
    DEFAULT_VENTILATION_CONTROLS,
    VENTILATION_CONTROLS,
    Combination,
    GenerationArguments,
    check_combinations,
    combinations,
    output_name,
    zone_arguments_errors,
    zone_input_arguments,
)

from ._mixed_mode import programs_of
from .test_comfort_hooks import SAMPLE_IDF, ZONES, _model, needs_idd
from .test_mixed_mode_control import ARGUMENTS

ONE = dict(comfort_standard=[1], category=[3], comfort_mode=[3])


# The output IDFs ----------------------------------------------------------------------------------------------------

def test_the_default_of_each_hvac_mode():
    assert DEFAULT_VENTILATION_CONTROLS == {0: 0, 1: 0, 2: ao.AUTOMATIC_OPENING}
    assert set(DEFAULT_VENTILATION_CONTROLS.values()) <= set(VENTILATION_CONTROLS)
    args = GenerationArguments(**ONE, hvac_mode=[0, 1, 2])
    assert args.ventilation_control is None
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        combos = list(combinations(args))
        check_combinations(args, combos)
    assert [(c.hvac_mode, c.ventilation_control) for c in combos] == [(0, None), (1, 0), (2, 4)]
    assert [re.search(r'HM_.*?VC_\w', output_name('m', c)).group() for c in combos] == [
        'HM_0[VC_X', 'HM_1[VC_0', 'HM_2[VC_4']
    # Those given are for all the HVAC modes that have them, as before, also one that is the default of another
    given = GenerationArguments(**ONE, hvac_mode=[1, 2], ventilation_control=[0, 4])
    assert [(c.hvac_mode, c.ventilation_control) for c in combinations(given)] == [(1, 0), (2, 0), (2, 4)]
    # An empty list is not the default: a list that a script has left without values
    empty = GenerationArguments(**ONE, hvac_mode=[2], ventilation_control=[])
    assert list(combinations(empty)) == []
    with pytest.raises(ValueError, match='ventilation_control is an empty list'):
        check_combinations(empty, [])


@pytest.mark.parametrize('given, mode, zone, expected', [
    # Nobody gives it: that of the HVAC mode of the zone, its own or that of the output IDF
    (None, 2, {}, (2, 4)), (None, 1, {}, (1, 0)), (None, 0, {}, (0, 0)),
    (None, 2, {'hvac_mode': 1}, (1, 0)), (None, 1, {'hvac_mode': 2}, (2, 4)), (None, 0, {'hvac_mode': 2}, (2, 4)),
    (None, 0, {'hvac_mode': 1}, (1, 0)), (None, 2, {'hvac_mode': 0}, (0, 0)),
    # The zone gives it
    (None, 2, {'ventilation_control': 0}, (2, 0)), (None, 1, {'hvac_mode': 2, 'ventilation_control': 1}, (2, 1)),
    # The call gives it: that of the output IDF, or the first one if it has none, as before
    ([3], 2, {}, (2, 3)), ([0], 1, {'hvac_mode': 2}, (2, 0)), ([1, 4], 0, {'hvac_mode': 2}, (2, 1)),
    ([2], 0, {'hvac_mode': 2, 'ventilation_control': 4}, (2, 4)),
])
def test_the_zones_with_their_own_hvac_mode(given, mode, zone, expected):
    args = GenerationArguments(**ONE, hvac_mode=[mode], ventilation_control=given)
    [combination] = combinations(args)
    arguments = zone_input_arguments(args, combination, zone)
    assert (arguments['hvac_mode'], arguments['ventilation_control']) == expected
    assert zone_arguments_errors(arguments, mixed_mode=True) == []


def test_a_control_given_that_the_hvac_mode_of_a_zone_does_not_have_is_an_error():
    args = GenerationArguments(**ONE, hvac_mode=[2], ventilation_control=[4])
    arguments = zone_input_arguments(args, Combination(1, 3, 3, 2, 4, 0.0, 50.0, 50.0, 0.1), {'hvac_mode': 1})
    assert zone_arguments_errors(arguments, mixed_mode=True) == [
        'ventilation_control 4 is not valid with hvac_mode 1']


@pytest.mark.parametrize('generation, zones, unused', [
    # Mixed mode: only the ventilation controls 2 and 3 use them. 4 is the default
    (dict(hvac_mode=[2]), {}, ['opening_factor_max_temp_diff', 'min_opening_factor']),
    (dict(hvac_mode=[0, 2], ventilation_control=[0, 1, 4]), {}, ['opening_factor_max_temp_diff', 'min_opening_factor']),
    (dict(hvac_mode=[2], ventilation_control=[0, 3]), {}, []), (dict(hvac_mode=[2], ventilation_control=[2]), {}, []),
    # Natural ventilation always uses them, if it has output IDFs
    (dict(hvac_mode=[1, 2]), {}, []), (dict(hvac_mode=[1], ventilation_control=[1]), {}, []),
    (dict(hvac_mode=[1, 2], ventilation_control=[4]), {}, ['opening_factor_max_temp_diff', 'min_opening_factor']),
    # One value for all the zones is for those that use it
    (dict(hvac_mode=[2]), {'Z1': {'ventilation_control': 2}}, []), (dict(hvac_mode=[2]), {'Z1': {'hvac_mode': 1}}, []),
    (dict(hvac_mode=[2]), {'Z1': {'ventilation_control': 0}}, ['opening_factor_max_temp_diff', 'min_opening_factor']),
    # Those of a zone are for it
    (dict(hvac_mode=[2], ventilation_control=[2]), {'Z1': {'ventilation_control': 4, 'min_opening_factor': 0.5}},
     ['min_opening_factor (Z1)']),
    (dict(hvac_mode=[0]), {'Z1': {'hvac_mode': 2, 'ventilation_control': 3, 'min_opening_factor': 0.5}}, []),
    # The defaults are not said
    (dict(hvac_mode=[2], ventilation_control=[3]), {'Z1': {'ventilation_control': 4, 'min_opening_factor': 0.25}}, []),
])
def test_the_arguments_of_the_opening_factor_that_no_window_uses(generation, zones, unused):
    from accim.sim.accis import _warn_unused_opening_factor, _zones_with_opening_factor

    args = GenerationArguments(**ONE, **generation, opening_factor_max_temp_diff=20, min_opening_factor=0.1)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        _warn_unused_opening_factor(vars(args), zones, _zones_with_opening_factor(args, zones))
    assert len(caught) == bool(unused)
    if unused:
        assert f'venting opening factor {unused} are not used' in str(caught[0].message)


@needs_idd
def test_addaccis_does_not_ask_it(tmp_path, monkeypatch):
    from accim.sim.accis import AddAccis, load_idf

    def refuse(question=''):
        raise AssertionError(f'asked: {question}')

    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(builtins, 'input', refuse)
    arguments = {name: value for name, value in ARGUMENTS.items() if name != 'ventilation_control'}
    with pytest.warns(UserWarning) as caught:
        AddAccis(**{**arguments, 'hvac_mode': [0, 1, 2]},
                 zone_arguments={'Block1:Zone2': {'hvac_mode': 2, 'opening_factor_max_temp_diff': 12}})
    [unused] = [str(item.message) for item in caught if 'opening factor' in str(item.message)]
    assert "['opening_factor_max_temp_diff (Block1:Zone2)'] are not used" in unused
    found = {re.search(r'HM_(\d).*VC_(\w)', path.name).groups(): load_idf(path)
             for path in tmp_path.glob('model[[]*.idf')}
    assert sorted(found) == [('0', 'X'), ('1', '0'), ('2', '4')]
    # The zone in mixed mode has it in the three of them, and the other one only in the last one
    assert {key[0]: sorted(ao.zones_with_automatic_opening(idf)) for key, idf in found.items()} == {
        '0': ZONES[1:], '1': ZONES[1:], '2': ZONES}


# modify_accis -------------------------------------------------------------------------------------------------------

def _controls(idf):
    """The HVAC mode and the ventilation control of each zone, in the order of ``ZONES``."""
    from accim.sim.ems.inputs import input_programs, read_inputs

    programs = input_programs(idf)
    assert sorted(programs) == ZONES
    return [(values['HVACmode'], values['VentCtrl']) for values in (read_inputs(programs[zone]) for zone in ZONES)]


def _has_the_programs(idf):
    """The zones with the programs of the automatic opening, those with ventilation control 4 in mixed mode."""
    programs = programs_of(idf)
    zones = [zone for zone in ZONES if f'{ao.OPENING_PREFIX}{zone}' in programs]
    assert (pl.VST_AT_THE_CENTRE_AUTOMATIC in programs['SetVST']) == ao.has_automatic_opening(idf) == bool(zones)
    return zones


@needs_idd
def test_the_first_call_gives_it_to_the_zones(tmp_path):
    from accim.sim.accis import modify_accis

    idf = _model(tmp_path, script_type='vrf_mm')
    # add_accis_to_idf leaves the model as always, with the windows open in full
    assert _controls(idf) == [(2, 0)] * 2 and _has_the_programs(idf) == []
    modify_accis(idf, comfort_standard=2, category=80, comfort_mode=3)
    assert _controls(idf) == [(2, 4)] * 2 and _has_the_programs(idf) == ZONES
    # The next calls keep what the zones have, whatever it is
    modify_accis(idf, category=90)
    assert _controls(idf) == [(2, 4)] * 2
    modify_accis(idf, ventilation_control=0)
    modify_accis(idf, category=80)
    assert _controls(idf) == [(2, 0)] * 2 and _has_the_programs(idf) == []


@needs_idd
@pytest.mark.parametrize('call, expected', [
    # Given, also with the value that the zones have
    (dict(ventilation_control=0), [(2, 0)] * 2), (dict(ventilation_control=3), [(2, 3)] * 2),
    # The HVAC mode of the first call, in all the zones or in one
    (dict(hvac_mode=1), [(1, 0)] * 2), (dict(hvac_mode=0), [(0, 0)] * 2), (dict(hvac_mode=2), [(2, 4)] * 2),
    (dict(zone_arguments={'Block1:Zone1': {'hvac_mode': 1}}), [(1, 0), (2, 4)]),
    (dict(zone_arguments={'Block1:Zone2': {'ventilation_control': 1}}), [(2, 4), (2, 1)]),
    (dict(ventilation_control=1, zone_arguments={'Block1:Zone2': {'ventilation_control': 4}}), [(2, 1), (2, 4)]),
])
def test_what_the_first_call_gives(tmp_path, call, expected):
    from accim.sim.accis import modify_accis

    idf = _model(tmp_path, script_type='vrf_mm')
    modify_accis(idf, **call)
    assert _controls(idf) == expected
    assert _has_the_programs(idf) == [zone for zone, own in zip(ZONES, expected) if own == (2, 4)]


@needs_idd
def test_modify_accis_says_which_arguments_of_the_opening_factor_do_nothing(tmp_path):
    from accim.sim.accis import modify_accis

    idf = _model(tmp_path, script_type='vrf_mm')
    with pytest.warns(UserWarning, match=r"\['opening_factor_max_temp_diff'\] are not used") as caught:
        modify_accis(idf, opening_factor_max_temp_diff=12, min_opening_factor=0.25)
    assert caught[0].filename == __file__
    with pytest.warns(UserWarning, match=r"\['min_opening_factor \(Block1_Zone1\)'\] are not used"):
        modify_accis(idf, zone_arguments={'Block1:Zone1': {'min_opening_factor': 0.5},
                                          'Block1:Zone2': {'min_opening_factor': 0.6, 'ventilation_control': 3}})
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        # One zone uses them, all of them do, and natural ventilation
        modify_accis(idf, opening_factor_max_temp_diff=15)
        modify_accis(idf, opening_factor_max_temp_diff=16, ventilation_control=2)
        modify_accis(idf, opening_factor_max_temp_diff=17, hvac_mode=1, ventilation_control=0)
        # Nothing said about them
        modify_accis(idf, hvac_mode=2, ventilation_control=4)


@needs_idd
def test_modify_accis_says_when_it_changes_a_control_that_somebody_may_have_given(tmp_path):
    from accim.sim.accis import modify_accis

    idf = _model(tmp_path, script_type='vrf_mm')
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        # The first call, which gives the default, and those that leave the control or cannot keep it
        modify_accis(idf, hvac_mode=2)
        modify_accis(idf, hvac_mode=1)
        modify_accis(idf, hvac_mode=2, ventilation_control=0)
        modify_accis(idf, hvac_mode=0)
    with pytest.warns(UserWarning, match='had ventilation control 0, the default of the HVAC mode that th') as caught:
        modify_accis(idf, hvac_mode=2)
    assert caught[0].filename == __file__
    assert _controls(idf) == [(2, 4), (2, 4)]


@pytest.mark.parametrize('hvac_mode, control, left_out', [
    ([1, 2], [4], 'natural ventilation only'), ([0, 1], [2, 3], 'natural ventilation only'),
    ([0, 2], [], 'ventilation_control is an empty list'),
    ([1, 2], [0, 4], ''), ([0, 2], [4], ''), ([0, 1, 2], None, ''),
])
def test_the_hvac_modes_without_output_idfs_are_told(hvac_mode, control, left_out):
    args = GenerationArguments(**ONE, hvac_mode=hvac_mode, ventilation_control=control)
    combos = list(combinations(args))
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        check_combinations(args, combos)
    assert len(caught) == bool(left_out)
    if left_out:
        assert left_out in str(caught[0].message) and 'some of hvac_mode' in str(caught[0].message)


@needs_idd
def test_a_zone_that_changes_its_hvac_mode(tmp_path):
    from accim.sim.accis import modify_accis

    idf = _model(tmp_path, script_type='vrf_mm')
    # The default of the HVAC mode that it had becomes that of the new one: until 2026-12-31 a zone kept it, and the
    # automatic opening is not of natural ventilation
    modify_accis(idf, hvac_mode=2)
    for mode, control in ((1, 0), (2, 4), (0, 0), (2, 4), (0, 0), (1, 0), (2, 4)):
        modify_accis(idf, hvac_mode=mode)
        assert _controls(idf) == [(mode, control)] * 2
        assert _has_the_programs(idf) == (ZONES if mode == 2 else [])
    # The call that repeats its HVAC mode changes nothing, and neither does another ventilation control
    for before, call, after in (
            (dict(hvac_mode=2, ventilation_control=0), 2, (2, 0)),
            (dict(hvac_mode=2, ventilation_control=0), 1, (1, 0)),
            (dict(hvac_mode=2, ventilation_control=1), 1, (1, 1)),
            (dict(hvac_mode=1, ventilation_control=1), 2, (2, 1)),
            (dict(hvac_mode=2, ventilation_control=3), 0, (0, 3))):
        modify_accis(idf, **before)
        modify_accis(idf, hvac_mode=call)
        assert _controls(idf) == [after] * 2, (before, call)
    # ... which is an error if the new one does not have it, as before
    modify_accis(idf, hvac_mode=2, ventilation_control=2)
    with pytest.raises(ValueError, match='ventilation_control 2 is not valid with hvac_mode 1.*It keeps'):
        modify_accis(idf, hvac_mode=1)
    # One zone changes, and the other one keeps its own
    modify_accis(idf, ventilation_control=4)
    modify_accis(idf, zone_arguments={ZONES[0]: {'hvac_mode': 1}})
    assert _controls(idf) == [(1, 0), (2, 4)] and _has_the_programs(idf) == ZONES[1:]


@needs_idd
def test_the_models_that_cannot_have_the_automatic_opening(tmp_path):
    from accim.sim.accis import modify_accis
    from accim.sim.ems.inputs import input_programs, read_inputs

    for name in ('ac', 'mm'):
        (tmp_path / name).mkdir()
    # Those in full air-conditioning have no windows that accim opens
    idf = _model(tmp_path / 'ac', script_type='vrf_ac')
    modify_accis(idf, category=2)
    assert not ao.has_automatic_opening(idf)
    assert {read_inputs(program)['VentCtrl'] for program in input_programs(idf).values()} == {0}

    # The programs of mixed mode of an earlier version of accim (the sensor of the design days is new in 1.1.0): the
    # zones
    # keep the ventilation control that they had, which only is an error if the call asks for the automatic opening
    idf = _model(tmp_path / 'mm', script_type='vrf_mm')
    sensor = idf.getobject('EnergyManagementSystem:Sensor', 'DesignDay')
    sensor.Name = 'Mine'
    modify_accis(idf, category=2)
    assert _controls(idf) == [(2, 0)] * 2
    for mode in (1, 2, 0, 2):
        modify_accis(idf, hvac_mode=mode)
        assert _controls(idf) == [(mode, 0)] * 2
    with pytest.raises(ValueError, match='are not those of mixed mode of this version'):
        modify_accis(idf, ventilation_control=4)
    sensor.Name = 'DesignDay'
    # A sensor of the model with the name of one that it needs is told, with both ways out
    own = idf.newidfobject('EnergyManagementSystem:Sensor', Name=f'{ZONES[1]}_HeatOut',
                           OutputVariable_or_OutputMeter_Index_Key_Name='BLOCK1:ZONE2',
                           OutputVariable_or_OutputMeter_Name='Zone Air Relative Humidity')
    modify_accis(idf, hvac_mode=1)
    before = _controls(idf)
    with pytest.raises(ValueError, match=r'Rename it, or give another ventilation_control \(0 to 3\)\.'):
        modify_accis(idf, hvac_mode=2)
    assert _controls(idf) == before
    modify_accis(idf, hvac_mode=2, ventilation_control=0)
    idf.removeidfobject(own)
    modify_accis(idf, ventilation_control=4)
    assert _has_the_programs(idf) == ZONES
