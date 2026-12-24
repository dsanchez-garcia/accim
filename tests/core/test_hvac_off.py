"""Tests of the option of mixed mode with neither heating nor cooling in a zone while its windows are open
(``hvac_off_with_windows_open``, :mod:`accim.sim.ems.hvac_off`, which the author asked for on 2026-12-24): its
argument, its lines in the Erl interpreter of accim (with the VRF systems of accim and with the existing HVAC systems,
alone and with the changeover from the cooling to the windows), the models that ``modify_accis`` and ``AddAccis``
write, and, with EnergyPlus, that its results are those of the rule ``off`` of ``tools/mixed_mode_rules.py``, the same
option as that script writes it, with which it was measured."""
import inspect
import itertools
import lzma
import re
import shutil
import warnings

import numpy as np
import pandas as pd
import pytest

from accim.sim.ems import changeover as ch
from accim.sim.ems import hvac_off as off
from accim.sim.ems import program_lines as pl

from .test_changeover import ACST, AHST, OUTPUTS, REPO, STEP, _erl, _programs, _study
from .test_changeover import _timestep as _timestep_without
from .test_comfort_hooks import EPW, SAMPLE_IDF, ZONES, _model, needs_energyplus, needs_idd

#: The thermostat of a zone with the option while its windows are open, and the one that accim leaves without it (that
#: of the timestep before: 55 and -55 °C in _timestep_without)
OFF, KEPT = (100.0, -100.0), (55.0, -55.0)


def _zone(existing_hvac=False, changeover=False, opening_factor=False):
    """The interpreter of the programs of a zone 'Z' and of its window 'Z_Win', those of accim or, with
    ``changeover``, those of the changeover, and of the program of the option. With ``opening_factor``, also the program
    SetMyVOF_<window> of accim."""
    if changeover:
        programs = {'Zone': ch.zone_program_lines('Z', existing_hvac),
                    'Window': ch.window_program_lines('Z_Win', 'Z', existing_hvac)}
    else:
        zone = pl.APPLY_AST_MIXED_MODE_EXISTING_HVAC if existing_hvac else pl.APPLY_AST_MIXED_MODE
        window = pl.SET_WINDOW_OPERATION_EXISTING_HVAC if existing_hvac else pl.SET_WINDOW_OPERATION
        programs = {'Zone': pl.format_lines(zone, zone='Z'), 'Window': pl.format_lines(window, window='Z_Win')}
    programs['Off'] = off.program_lines('Z', ['Z_Win'])
    if opening_factor:
        programs['MyVOF'] = pl.format_lines(pl.SET_MY_VOF, window='Z_Win')
    erl = _erl(programs)
    if changeover:
        for line in ch.init_program_lines(['Z']):
            erl.set(line.split()[1], 0.0)
    return erl


def _timestep(erl, *args, value=1.0, **kwargs):
    """Run the programs of the zone and of its window for a timestep (:func:`tests.core.test_changeover._timestep`),
    and then that of the option; return the outputs before it and after it."""
    before = _timestep_without(erl, *args, **kwargs)
    erl.set('HVACoffVent', value)
    erl.run('Off')
    return before, tuple(erl.get(name) for name in OUTPUTS)


def test_the_argument():
    from accim.sim.accis import AddAccis, modify_accis
    from accim.sim.ems.inputs import ZONE_ARGUMENTS, input_values

    assert (off.ARGUMENT, off.INPUT) == ('hvac_off_with_windows_open', 'HVACoffVent')
    # Off by default, and modify_accis leaves each zone as it is if it does not get it
    assert inspect.signature(AddAccis.__init__).parameters[off.ARGUMENT].default is False
    assert inspect.signature(modify_accis).parameters[off.ARGUMENT].default is None
    assert off.ARGUMENT in ZONE_ARGUMENTS
    for value in (True, np.True_, 1, 1.0, np.int64(1)):
        assert off.check_hvac_off(value) is True
    for value in (False, np.False_, 0, 0.0, np.int64(0)):
        assert off.check_hvac_off(value) is False
    for wrong in (None, 2, -1, 0.5, float('nan'), 'True', '1', [True], ()):
        with pytest.raises(ValueError, match='hvac_off_with_windows_open must be True or False, not '):
            off.check_hvac_off(wrong)
    with pytest.raises(ValueError, match=r"must be True or False \(zone 'Office'\), not 'yes'\."):
        off.check_hvac_off('yes', where='Office')
    # The input of a zone: 1 with the option, and none without it
    assert input_values({'hvac_off_with_windows_open': True}) == {'HVACoffVent': 1}
    assert input_values({'hvac_off_with_windows_open': False}) == {}
    assert input_values({'hvac_mode': 2}) == {'HVACmode': 2}
    with pytest.raises(ValueError, match='hvac_off_with_windows_open must be True or False'):
        input_values({'hvac_off_with_windows_open': 'no'})


def test_the_lines_of_the_program():
    assert off.program_lines('Z', ['Z_Win1', 'Z_Win2']) == [
        'if (HVACoffVent == 1) && (HVACmode == 2)',
        'set HVACoffOpening = 0',
        'set HVACoffOpening = HVACoffOpening + Z_Win1_VentOpenFact',
        'set HVACoffOpening = HVACoffOpening + Z_Win2_VentOpenFact',
        'if HVACoffOpening > 0',
        'set ACST_Act_Z = 100',
        'set AHST_Act_Z = -100',
        'elseif Occ_count_Z > 0',
        'set ACST_Act_Z = roundedACST',
        'set AHST_Act_Z = roundedAHST',
        'endif',
        'endif']
    # The setpoints while the windows are open are those that accim gives to a zone without occupants
    assert {'set acst_act_{zone} = 100', 'set ahst_act_{zone} = -100'} <= {
        line.lower() for line in pl.APPLY_AST_MIXED_MODE}
    # One window open is enough, and the setpoints come back with all of them closed
    erl = _erl({'Off': off.program_lines('Z', ['Z_Win1', 'Z_Win2'])})
    for name, value in dict(HVACoffVent=1, HVACmode=2, Occ_count_Z=2, roundedACST=ACST, roundedAHST=AHST).items():
        erl.set(name, value)
    for first, second, expected in ((0.0, 0.0, (ACST, AHST)), (0.4, 0.0, OFF), (0.0, 0.02, OFF), (1.0, 1.0, OFF)):
        for name, value in dict(Z_Win1_VentOpenFact=first, Z_Win2_VentOpenFact=second, ACST_Act_Z=KEPT[0],
                                AHST_Act_Z=KEPT[1]).items():
            erl.set(name, value)
        erl.run('Off')
        assert (erl.get('ACST_Act_Z'), erl.get('AHST_Act_Z')) == expected, (first, second)


@pytest.mark.parametrize('changeover', [False, True])
@pytest.mark.parametrize('existing_hvac', [False, True])
def test_only_the_thermostat_changes_and_only_with_the_windows_open(existing_hvac, changeover):
    # In every HVAC mode and ventilation control, on the design days and without occupants, the option changes nothing
    # but the thermostat of HVAC mode 2 in the timesteps with the windows open, which gets no setpoints: accim leaves
    # there those of the timestep before, and the changeover, the heating one
    erl = _zone(existing_hvac, changeover)
    cases = itertools.product(
        (22.0, 24.9, 25.0, 25.1, 27.0, 27.9, 28.0, 28.1),   # the operative temperature, around VST and ACST
        (5.0, 20.0, 24.9, 27.5, 30.0),                      # the outdoor air: below its minimum, cooler, warmer
        ((0.0, 0.0), (500.0, 0.0), (0.0, 500.0)),           # what the HVAC system cooled and heated
        (0.0, 2.0), (3.0, 12.0), (0.0, 1.0, 2.0, 3.0), (0.0, 1.0, 2.0), (0.0, 1.0))
    opened, others = set(), set()
    for operative, outdoor, (cooling, heating), occupants, wind, control, mode, design_day in cases:
        if mode == 1 and control > 1:
            continue
        arguments = dict(cooling=cooling, heating=heating, occupants=occupants, wind=wind, control=control, mode=mode,
                         design_day=design_day)
        before, after = _timestep(erl, operative, outdoor, **arguments)
        if mode == 2 and before[3] > 0:
            assert before[:2] == ((100.0, KEPT[1]) if changeover else KEPT), (operative, outdoor, arguments)
            assert after == (*OFF, *before[2:]), (operative, outdoor, arguments)
            opened.add(before[2:])
        else:
            assert after == before, (operative, outdoor, arguments)
            others.add(before)
    # The cases have the windows open with both opening factors (a full one with ventilation controls 0 and 1); and,
    # among the others, the setpoints of the comfort standard, a zone without occupants, and the natural ventilation
    # of HVAC mode 1, whose thermostats never have setpoints
    assert opened == {(STEP, 0.4), (STEP, 1.0)}
    assert {(ACST, AHST, 0.0, 0.0), (*OFF, 0.0, 0.0), (*OFF, STEP, 0.4)} <= others


def test_the_input_that_is_edited_to_0_leaves_the_programs_of_accim():
    # The arguments can be changed in the programs SetInputData_<zone> of an output IDF: with 0 the program of the
    # option, which the model keeps, does nothing
    for existing_hvac, changeover in itertools.product((False, True), repeat=2):
        before, after = _timestep(_zone(existing_hvac, changeover), 27.0, 20.0, value=0.0)
        assert after == before == ((100.0 if changeover else KEPT[0]), KEPT[1], STEP, 0.4)


def test_the_coil_does_not_start_with_the_windows_open():
    # What the author saw in a figure of the setpoints of the causal band in Seville (8 July at 13:20): the cooling
    # setpoint of the comfort standard rises while the windows are open; the thermostat keeps that of the last timestep
    # with them closed; the zone gets to it, 2 K below the setpoint of the timestep, and the coil cools with the
    # windows open, which close in the next timestep because the coil had load, and open again after it
    rows = [(28.6, 25.4), (28.9, 26.6), (29.6, 27.7), (30.7, 28.6), (30.6, 28.9), (30.6, 28.7), (30.6, 28.8)]

    def run(value):
        erl, load, found = _zone(), 0.0, []
        for name, number in dict(ACST_Act_Z=28.6, AHST_Act_Z=19.0, VentHours_Z=0.0, Z_Win_VentOpenFact=0.0,
                                 Z_Win_MyVOF=0.8, HVACmode=2, VentCtrl=2, VST=25.5, roundedAHST=19.0, MinOutTemp=-31,
                                 MaxWindSpeed=50, DesignDay=0, ZoneTimeStep=STEP, Occ_count_Z=5, Z_Win_Occ_count=5,
                                 HVACoffVent=value, Z_HeatCoil=0, Z_Win_HeatCoil=0).items():
            erl.set(name, number)
        for setpoint, operative in rows:            # every 10 minutes, with the outdoor air 1.2 K cooler
            for name in ('Z', 'Z_Win'):
                for suffix, number in (('_OpT', operative), ('_OutT', operative - 1.2), ('_WindSpeed', 2),
                                       ('_CoolCoil', load)):
                    erl.set(name + suffix, number)
            erl.set('roundedACST', setpoint)
            erl.set('ACSTnoTol', setpoint + 0.1)
            for program in ('Zone', 'Window', 'Off'):
                erl.run(program)
            # The coil of the timestep, which the programs of the next one read
            load = 2170.0 if operative >= erl.get('ACST_Act_Z') else 0.0
            found.append((erl.get('Z_Win_VentOpenFact') > 0, load > 0, erl.get('ACST_Act_Z')))
        return found

    without, with_option = run(0), run(1)
    assert without == [(False, False, 28.6), (True, False, 28.6), (True, False, 28.6), (True, True, 28.6),
                       (False, False, 30.6), (True, False, 30.6), (True, False, 30.6)]
    # With the option, the windows stay open, and the coil has no load in any timestep
    assert with_option == [(False, False, 28.6)] + [(True, False, 100.0)] * 6


@pytest.mark.parametrize('changeover', [False, True])
@pytest.mark.parametrize('existing_hvac', [False, True])
def test_the_windows_that_an_opening_factor_of_0_shuts_are_closed_windows(existing_hvac, changeover):
    # With ventilation controls 2 and 3 and a minimum opening factor of 0, the windows that the program of the zone has
    # open are shut when the outdoor air is 6 K cooler than the zone or more (SetMyVOF_<window>): in those timesteps
    # the zone has its setpoints, both of them, or it would have neither windows nor HVAC system
    def run(operative, outdoor, control, minimum_factor=0.0, occupants=2.0):
        erl = _zone(existing_hvac, changeover, opening_factor=True)
        return _timestep(erl, operative, outdoor, control=control, minimum_factor=minimum_factor, occupants=occupants,
                         narrowest_difference=1.0)[1]

    for control in (2.0, 3.0):
        assert run(26.5, 19.5, control) == (ACST, AHST, STEP, 0.0)                          # 7 K cooler
        assert run(26.5, 19.5, control, minimum_factor=0.25) == (*OFF, STEP, 0.25)
        assert run(26.5, 20.6, control) == pytest.approx((*OFF, STEP, 0.02))                # 5.9 K
        # At 6 K the opening factor is 0 too (but for the rounding of its line, which gives -2e-16)
        assert run(26.5, 20.5, control) == pytest.approx((ACST, AHST, STEP, 0.0), abs=1e-12)
        # A negative minimum opening factor (modify_accis accepts it) shuts the windows too
        assert run(26.5, 19.5, control, minimum_factor=-0.1) == pytest.approx((ACST, AHST, STEP, -0.1))
        assert run(26.5, 19.5, control, occupants=0.0) == (*OFF, 0.0, 0.0)
    # With ventilation controls 0 and 1 the windows open fully, whatever the difference
    for control in (0.0, 1.0):
        assert run(26.5, 19.5, control) == (*OFF, STEP, 1.0)


def test_the_option_with_a_changeover():
    # A changeover opens the windows although the coil cooled in the timestep before: with the option there is no
    # heating setpoint either, and the state of the changeover is as without it
    with_option, without = _zone(changeover=True), _zone(changeover=True)
    rows = [(28.2, 26.0, 800.0), (28.4, 26.0, 0.0), (28.3, 26.0, 0.0), (27.9, 26.0, 0.0), (28.1, 26.0, 0.0),
            (28.0, 20.0, 800.0), (24.9, 20.0, 0.0), (26.0, 20.0, 0.0)]
    opened = []
    for operative, outdoor, cooling in rows:
        before, after = _timestep(with_option, operative, outdoor, cooling=cooling)
        assert before == _timestep_without(without, operative, outdoor, cooling=cooling)
        assert before[:2] == ((100.0, KEPT[1]) if before[3] > 0 else (ACST, AHST))
        assert after == ((*OFF, STEP, 0.4) if before[3] > 0 else before)
        for name in ch.STATE:
            assert with_option.get(f'{name}_Z') == without.get(f'{name}_Z')
        opened.append(after[3] > 0)
    assert opened == [True, True, True, True, False, False, False, True]


def test_the_box_of_the_graphical_user_interface(tmp_path):
    from accim.gui import forms

    assert forms.ADD_ACCIS_DEFAULTS[off.ARGUMENT] is False
    for names in (forms.PREDEFINED_MODEL_PARAMETERS, forms.CUSTOM_MODEL_PARAMETERS, forms.HOOK_ACCIS_PARAMETERS):
        assert off.ARGUMENT in names
    form = dict(forms.ADD_ACCIS_DEFAULTS, folder=str(tmp_path), idfs=['model.idf'], script_type='vrf_mm')
    # Not checked, AddAccis does not get the argument
    assert off.ARGUMENT not in forms.add_accis_arguments(form)
    form[off.ARGUMENT] = True
    for script_type in ('vrf_mm', 'ex_mm'):
        assert forms.add_accis_arguments(dict(form, script_type=script_type))[off.ARGUMENT] is True
    # It is of mixed mode: the other script types do not get it, whatever the box says
    for script_type in ('vrf_ac', 'ex_ac'):
        assert off.ARGUMENT not in forms.add_accis_arguments(dict(form, script_type=script_type))
    with pytest.raises(forms.FormError, match='with the PMV-based setpoints, accim does not open the windows'):
        forms.add_accis_arguments(dict(form, setpoint_type='pmv'))
    # The arguments of each zone: True or False (or 1 or 0, as in the EMS)
    for text, value in (('True', True), ('false', False), ('1', True), ('0', False)):
        assert forms.parse_zone_arguments(f'hvac_off_with_windows_open={text}, category=2') == {
            off.ARGUMENT: value, 'category': 2}
    rows = [('Block1:Zone2', 'hvac_off_with_windows_open = False')]
    arguments = forms.add_accis_arguments(dict(form, zone_arguments=rows))
    assert arguments['zone_arguments'] == {'Block1:Zone2': {off.ARGUMENT: False}}


def _objects(idf):
    """Every object of a model, with its fields, in the order of the model."""
    return {key: [[str(field) for field in item.obj] for item in items] for key, items in idf.idfobjects.items()
            if len(items)}


def _windows(programs, zone):
    return [line[len('run SetWindowOperation_'):] for line in programs[f'RunACCIS_{zone}']
            if line.startswith('run SetWindowOperation_')]


def _with_option(stock, zones):
    """The programs of a model after the option is given to some zones, from those of before."""
    expected = dict(stock)
    for zone in zones:
        windows = _windows(stock, zone)
        run = stock[f'RunACCIS_{zone}']
        last = run.index(f'run SetWindowOperation_{windows[-1]}') + 1
        expected[f'RunACCIS_{zone}'] = run[:last] + [f'run ApplyHVACoff_{zone}'] + run[last:]
        expected[f'ApplyHVACoff_{zone}'] = off.program_lines(zone, windows)
        expected[f'SetInputData_{zone}'] = stock[f'SetInputData_{zone}'] + ['set HVACoffVent = 1']
    return expected


@needs_idd
def test_modify_accis_gives_the_option_to_the_zones_and_takes_it_away(tmp_path):
    from accim.sim.accis import load_idf, modify_accis

    idf = _model(tmp_path, script_type='vrf_mm')
    # (the first call of modify_accis gives every zone the initial values of the arguments that nobody gave)
    modify_accis(idf, hvac_mode=2, ventilation_control=2)
    stock, text = _programs(idf), _objects(idf)
    assert not off.has_hvac_off(idf) and all(len(_windows(stock, zone)) == 3 for zone in ZONES)
    # False in a model without it, and a wrong value, change nothing
    modify_accis(idf, hvac_off_with_windows_open=False)
    modify_accis(idf, zone_arguments={ZONES[1]: {'hvac_off_with_windows_open': False}})
    with pytest.raises(ValueError, match="hvac_off_with_windows_open must be True or False, not 'on'"):
        modify_accis(idf, hvac_off_with_windows_open='on')
    with pytest.raises(ValueError, match=rf"must be True or False \(zone '{ZONES[0]}'\), not 2"):
        modify_accis(idf, zone_arguments={ZONES[0]: {'hvac_off_with_windows_open': 2}})
    assert _objects(idf) == text

    # One zone gets it: its input, its program and the line that runs it; the other zone and the other programs, as
    # they were
    modify_accis(idf, zone_arguments={ZONES[0]: {'hvac_off_with_windows_open': True}})
    assert _programs(idf) == _with_option(stock, [ZONES[0]]) and off.has_hvac_off(idf)
    declared = [str(variable.Erl_Variable_1_Name) for variable
                in idf.idfobjects['EnergyManagementSystem:GlobalVariable']]
    assert declared.count('HVACoffVent') == 1
    # Then both of them; and all but one, which goes back to the programs of accim
    modify_accis(idf, hvac_off_with_windows_open=True)
    both = _programs(idf)
    assert both == _with_option(stock, ZONES)
    modify_accis(idf, hvac_off_with_windows_open=True, zone_arguments={ZONES[0]: {'hvac_off_with_windows_open': False}})
    assert _programs(idf) == _with_option(stock, [ZONES[1]])
    # None (the default) leaves each zone as it is, whatever else the call changes
    modify_accis(idf, max_wind_speed=50)
    assert _programs(idf) == _with_option(stock, [ZONES[1]])
    # Given again, or written again, it changes nothing
    modify_accis(idf, hvac_off_with_windows_open=True)
    assert _programs(idf) == both
    given = _objects(idf)
    modify_accis(idf, hvac_off_with_windows_open=True)
    off.set_hvac_off_code(idf)
    assert _objects(idf) == given
    # The model is read with it (the lines of comments of the programs are not in the file)
    def without_comments(programs):
        return {name: [line for line in lines if not line.startswith('!')] for name, lines in programs.items()}

    _save(idf, tmp_path / 'off.idf')
    again = load_idf(tmp_path / 'off.idf')
    assert _programs(again) == without_comments(both) and off.has_hvac_off(again)
    # Taken away, from this model and from the one read, the model is that of before
    modify_accis(idf, hvac_off_with_windows_open=False)
    assert _objects(idf) == text
    modify_accis(again, hvac_off_with_windows_open=False)
    assert _programs(again) == without_comments(stock) and not off.has_hvac_off(again)


@needs_idd
def test_the_option_and_the_changeover_in_the_same_model(tmp_path):
    from accim.sim.accis import modify_accis

    # Whichever comes first, or both in a call: the same programs, those of the changeover and that of the option
    given = dict(changeover_temp_diff=2), dict(hvac_off_with_windows_open=True)
    found = []
    for number, calls in enumerate(([*given], [*reversed(given)], [{**given[0], **given[1]}])):
        folder = tmp_path / str(number)
        folder.mkdir()
        idf = _model(folder, script_type='vrf_mm')
        modify_accis(idf, hvac_mode=2, ventilation_control=2)
        for call in calls:
            modify_accis(idf, **call)
        found.append(_programs(idf))
        assert ch.has_changeover(idf) and off.has_hvac_off(idf)
    first = found[0]
    for programs in found:
        for zone in ZONES:
            windows = _windows(first, zone)
            assert programs[f'ApplyAST_{zone}'] == ch.zone_program_lines(zone)
            assert programs[f'ApplyHVACoff_{zone}'] == off.program_lines(zone, windows)
            assert programs[f'RunACCIS_{zone}'] == first[f'RunACCIS_{zone}']
            assert sorted(programs[f'SetInputData_{zone}']) == sorted(first[f'SetInputData_{zone}'])
        assert {name: lines for name, lines in programs.items() if not name.startswith('SetInputData_')} == {
            name: lines for name, lines in first.items() if not name.startswith('SetInputData_')}
    # Without the option, the changeover stays
    modify_accis(idf, hvac_off_with_windows_open=False)
    assert ch.has_changeover(idf) and not off.has_hvac_off(idf)
    assert _programs(idf)[f'ApplyAST_{ZONES[0]}'] == ch.zone_program_lines(ZONES[0])


@needs_idd
def test_the_option_is_of_mixed_mode_and_of_this_version(tmp_path, monkeypatch):
    from accim.sim import accis

    idf = _model(tmp_path, script_type='vrf_ac')
    text = _objects(idf)
    for arguments in (dict(hvac_off_with_windows_open=True),
                      dict(zone_arguments={ZONES[1]: {'hvac_off_with_windows_open': True}})):
        with pytest.raises(ValueError, match='hvac_off_with_windows_open needs a model in mixed mode'):
            accis.modify_accis(idf, **arguments)
    assert _objects(idf) == text
    # The function that writes the programs, with an input that somebody writes in such a model
    off.set_hvac_off_input(idf.getobject('EnergyManagementSystem:Program', f'SetInputData_{ZONES[0]}'), True)
    text = _objects(idf)
    with pytest.raises(ValueError, match=rf"is of mixed mode .* in the zones \['{ZONES[0]}'\]"):
        off.set_hvac_off_code(idf)
    assert _objects(idf) == text
    # False asks for what such a model has already: the programs without it
    off.set_hvac_off_input(idf.getobject('EnergyManagementSystem:Program', f'SetInputData_{ZONES[0]}'), False)
    accis.modify_accis(idf, hvac_off_with_windows_open=False)
    assert not off.has_hvac_off(idf) and not any(name.startswith('ApplyHVACoff_') for name in _programs(idf))
    # A model with the ACCIS of an earlier version of accim (without the programs SetInputData_<zone>)
    monkeypatch.setattr(accis, 'input_programs', lambda idf: {})
    with pytest.raises(ValueError, match='earlier version of accim, which has no hvac_off_with_windows_open'):
        accis.modify_accis(idf, hvac_off_with_windows_open=True)


@needs_idd
def test_a_zone_without_windows_that_accim_opens(tmp_path):
    from accim.sim.accis import modify_accis
    from accim.sim.ems.programs import set_program_lines

    def without_windows(idf, zone):
        program = idf.getobject('EnergyManagementSystem:Program', f'RunACCIS_{zone}')
        set_program_lines(program, [line for line in _programs(idf)[f'RunACCIS_{zone}']
                                    if not line.startswith('run SetWindowOperation_')])

    idf = _model(tmp_path, script_type='vrf_mm')
    modify_accis(idf, hvac_mode=2)
    without_windows(idf, ZONES[0])
    with warnings.catch_warnings():
        # The other zone has windows: nothing to say
        warnings.simplefilter('error')
        modify_accis(idf, hvac_off_with_windows_open=True)
    programs = _programs(idf)
    assert f'ApplyHVACoff_{ZONES[1]}' in programs and f'ApplyHVACoff_{ZONES[0]}' not in programs
    assert not any('ApplyHVACoff' in line for line in programs[f'RunACCIS_{ZONES[0]}'])
    without_windows(idf, ZONES[1])
    with pytest.warns(UserWarning, match='have hvac_off_with_windows_open and no windows that accim opens'):
        modify_accis(idf, hvac_off_with_windows_open=True)
    assert not any(name.startswith('ApplyHVACoff_') for name in _programs(idf))


@needs_idd
def test_addaccis_writes_the_option_in_its_output_idfs(tmp_path, monkeypatch):
    from accim.sim.accis import AddAccis, load_idf

    arguments = dict(script_type='vrf_mm', supply_air_temp_input_method='temperature difference',
                     output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                     energyplus_version='auto', setpoint_type='temperature', comfort_standard=[1], category=[2],
                     comfort_mode=[3], hvac_mode=[2], ventilation_control=[2], confirm=True, verbose=False)

    def run(name, **changed):
        folder = tmp_path / name
        folder.mkdir()
        shutil.copy(SAMPLE_IDF, folder / 'model.idf')
        monkeypatch.chdir(folder)
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            AddAccis(**{**arguments, **changed})
        [path] = folder.glob('model[[]*.idf')
        return path.name, load_idf(path)

    # Without it (the default, or False), the output IDF has none of its objects: that of before
    name, idf = run('none')
    stock = _programs(idf)
    assert not off.has_hvac_off(idf) and 'HVACoff' not in str(_objects(idf))
    assert _objects(run('false', hvac_off_with_windows_open=False)[1]) == _objects(idf)
    # In all the zones, in one, and in all but one; the name of the output IDF does not have it, as it does not have
    # the changeover
    for folder, given, zones in (
            ('all', dict(hvac_off_with_windows_open=True), ZONES),
            ('one', dict(zone_arguments={'Block1:Zone1': {'hvac_off_with_windows_open': True}}), ZONES[:1]),
            ('others', dict(hvac_off_with_windows_open=True,
                            zone_arguments={'Block1:Zone1': {'hvac_off_with_windows_open': False}}), ZONES[1:])):
        other_name, idf = run(folder, **given)
        assert other_name == name
        found, expected = _programs(idf), _with_option(stock, zones)
        assert {program for program in found if found[program] != expected.get(program)} <= {
            f'SetInputData_{zone}' for zone in zones} and set(found) == set(expected), folder
        for zone in zones:
            assert sorted(found[f'SetInputData_{zone}']) == sorted(expected[f'SetInputData_{zone}'])
    # With the changeover too (the golden master has it with the existing HVAC systems: b28)
    _, idf = run('both', hvac_off_with_windows_open=True, changeover_temp_diff=2)
    assert ch.has_changeover(idf) and off.has_hvac_off(idf)
    programs = _programs(idf)
    for zone in ZONES:
        assert programs[f'ApplyAST_{zone}'] == ch.zone_program_lines(zone)
        assert programs[f'ApplyHVACoff_{zone}'] == off.program_lines(zone, _windows(programs, zone))

    # It needs mixed mode and the adaptive setpoints, before anything is written
    folder = tmp_path / 'wrong'
    folder.mkdir()
    shutil.copy(SAMPLE_IDF, folder / 'model.idf')
    monkeypatch.chdir(folder)
    air_conditioned = dict(arguments, script_type='vrf_ac', hvac_mode=[0], ventilation_control=[0])
    for given in (dict(hvac_off_with_windows_open=True),
                  dict(zone_arguments={'Block1:Zone1': {'hvac_off_with_windows_open': True}})):
        with pytest.raises(ValueError, match="hvac_off_with_windows_open needs mixed mode .* not 'vrf_ac'"):
            AddAccis(**air_conditioned, **given)
    with pytest.raises(ValueError, match="hvac_off_with_windows_open needs setpoint_type 'temperature'"):
        AddAccis(**dict(arguments, setpoint_type='pmv'), hvac_off_with_windows_open=True)
    with pytest.raises(ValueError, match="hvac_off_with_windows_open must be True or False, not 'yes'"):
        AddAccis(**arguments, hvac_off_with_windows_open='yes')
    with pytest.raises(ValueError, match=r"must be True or False \(zone 'Block1:Zone1'\), not 3"):
        AddAccis(**arguments, zone_arguments={'Block1:Zone1': {'hvac_off_with_windows_open': 3}})
    assert [path.name for path in folder.iterdir()] == ['model.idf']
    # In HVAC modes 0 and 1 it acts in no timestep: a warning, but not if a zone has HVAC mode 2
    with pytest.warns(UserWarning, match=r'acts in HVAC mode 2 \(mixed mode\) only, and the output IDFs have '
                                         r'hvac_mode=\[0\]'):
        AddAccis(**dict(arguments, hvac_mode=[0], ventilation_control=[0]), hvac_off_with_windows_open=True)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        AddAccis(**dict(arguments, hvac_mode=[0], ventilation_control=[0]), hvac_off_with_windows_open=True,
                 zone_arguments={'Block1:Zone1': {'hvac_mode': 2}})
    assert not [warning for warning in caught if 'hvac_off_with_windows_open' in str(warning.message)]


# EnergyPlus ---------------------------------------------------------------------------------------------------------

def _save(idf, path):
    from accim.sim.accis import units_from_table

    with units_from_table():        # (eppy writes the same file in a fraction of the time)
        idf.saveas(str(path))


def _run(folder, names, processes=3):
    """Simulate the models <name>.idf of a folder in Seville, each one in the folder <name>."""
    from accim.sim.energyplus_api import run_simulations

    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        results = run_simulations([(folder / f'{name}.idf', EPW, {'output_directory': folder / name,
                                                                  'output_prefix': 'run'}) for name in names],
                                  processes=processes)
    assert all(result.success for result in results), [result.error for result in results]
    for name in names:
        assert '** Severe' not in (folder / name / 'run.err').read_text(errors='replace')


def _coils(frame, openings, loads):
    """The timesteps in which a zone has a window open, and in which its HVAC system has load: the columns of the
    outputs at timestep frequency whose names have the texts given."""
    def found(texts):
        columns = [column for column in frame.columns if column.endswith('(TimeStep)')
                   and all(text.upper() in column.upper() for text in texts)]
        assert columns, texts
        return (frame[columns] > 0).any(axis=1).to_numpy()

    return found(openings), np.any([found(texts) for texts in loads], axis=0)


@needs_energyplus
def test_the_option_in_energyplus(tmp_path):
    # Measured on 2026-12-24 (EnergyPlus 25.1; the sample model in Seville, 1 to 6 November, EN 16798-1, HVAC mode 2
    # and ventilation control 0; the hours of its two zones together): in the model of accim, the coils heat with the
    # windows open in 5.8 h and cool in 0.3 h; with the option, in none, and its results are those of the rule off of
    # tools/mixed_mode_rules.py (the same option as that script writes it, with which it was measured in a year), in
    # every column and row. With the changeover (2 K) too, they are those of the rule chg2
    from accim.sim.accis import load_idf, modify_accis

    rules = _study()
    model = _model(tmp_path, script_type='vrf_mm')
    run_period = model.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 11, 1
    run_period.End_Month, run_period.End_Day_of_Month = 11, 6
    modify_accis(model, min_outdoor_temp_offset=50, max_wind_speed=50)
    rules.add_timestep_outputs(model)
    zones = rules.mixed_mode_zones(model)
    _save(model, tmp_path / 'base.idf')
    option, changeover = dict(hvac_off_with_windows_open=True), dict(changeover_temp_diff=2)
    models = dict(stock={}, option=option, off=dict(thermostat='off'), option_changeover={**option, **changeover},
                  chg2=dict(thermostat='off', changeover=2.0))
    for name, arguments in models.items():
        model = load_idf(tmp_path / 'base.idf')
        if 'thermostat' in arguments:
            rules.apply_rule(model, **arguments)
        elif arguments:
            modify_accis(model, **arguments)
        _save(model, tmp_path / f'{name}.idf')
    _run(tmp_path, models)
    frames = {name: pd.read_csv(tmp_path / name / 'run.csv') for name in models}
    for package, script in (('option', 'off'), ('option_changeover', 'chg2')):
        common = [column for column in frames[package].columns if column != 'Date/Time']
        assert len(common) > 100 and set(common) <= set(frames[script].columns)
        for column in common:
            assert np.array_equal(frames[package][column].to_numpy(dtype=float),
                                  frames[script][column].to_numpy(dtype=float), equal_nan=True), (package, column)
    rows = {name: rules.indicators(tmp_path / name / 'run.csv', zones, 6) for name in models}
    heating, cooling = 'Windows open and heating (h)', 'Windows open and cooling (h)'
    assert rows['stock'][heating] > 3 and rows['stock'][cooling] > 0
    for name in ('option', 'option_changeover'):
        assert rows[name][heating] == rows[name][cooling] == 0
        assert rows[name]['Windows open (h)'] > rows['stock']['Windows open (h)']
    # What it costs: the zones cool below the heating setpoint before their windows close, 4.2 h instead of 1 h (by
    # 1.2 K at most, instead of 0.5 K), with 4.8 h of heating instead of 8.2 h
    assert rows['option']['Heating (h)'] < rows['stock']['Heating (h)'] - 1
    assert rows['option']['Below the heating limit (h)'] > rows['stock']['Below the heating limit (h)'] + 1


@needs_energyplus
def test_the_option_with_the_existing_hvac_systems_in_energyplus(tmp_path):
    # Measured on 2026-12-24 (EnergyPlus 25.1; the sample model with PTACs, 'ex_mm', EN 16798-1, HVAC mode 2 and
    # ventilation control 2, 4 to 6 November in Seville): the PTACs of the two zones heat or cool in 4 and 2 timesteps
    # with the windows open, and with the option in none
    from accim.sim.accis import add_accis_to_idf, load_idf, modify_accis

    from ._optional import read_model

    source = tmp_path / 'exptac.idf'
    source.write_bytes(lzma.decompress(
        (REPO / 'tests' / 'core' / 'golden_master' / 'inputs' / 'exptac.idf.xz').read_bytes()))
    model = read_model(source)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        add_accis_to_idf(model, script_type='ex_mm', output_type='standard', output_frequencies=['timestep'],
                         keep_existing_outputs=False, setpoint_type='temperature', verbose=False)
    run_period = model.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 11, 4
    run_period.End_Month, run_period.End_Day_of_Month = 11, 6
    modify_accis(model, hvac_mode=2, ventilation_control=2)
    for name in ('AFN Surface Venting Window or Door Opening Factor', 'Zone Air System Sensible Heating Rate',
                 'Zone Air System Sensible Cooling Rate'):
        model.newidfobject('Output:Variable', Key_Value='*', Variable_Name=name, Reporting_Frequency='Timestep')
    _save(model, tmp_path / 'stock.idf')
    model = load_idf(tmp_path / 'stock.idf')
    modify_accis(model, hvac_off_with_windows_open=True)
    _save(model, tmp_path / 'option.idf')
    _run(tmp_path, ('stock', 'option'), processes=2)
    both = {}
    for name in ('stock', 'option'):
        frame = pd.read_csv(tmp_path / name / 'run.csv')
        for zone in ('BLOCK1:ZONE1', 'BLOCK1:ZONE2'):
            opened, loaded = _coils(frame, (zone, 'Opening Factor'), [(zone, 'Air System Sensible Heating Rate'),
                                                                      (zone, 'Air System Sensible Cooling Rate')])
            assert opened.sum() > 6
            both[name, zone] = int((opened & loaded).sum())
    assert both['stock', 'BLOCK1:ZONE1'] > 0 and both['stock', 'BLOCK1:ZONE2'] > 0
    assert both['option', 'BLOCK1:ZONE1'] == both['option', 'BLOCK1:ZONE2'] == 0


@needs_energyplus
def test_the_checks_of_a_simulation_with_the_option(tmp_path, capsys):
    # An output IDF of AddAccis with the option in one of its two zones (EN 16798-1, HVAC mode 2, ventilation control
    # 2, the detailed outputs at timestep frequency; 26 to 28 February in Seville): verify_accim_simulation expects the
    # setpoints and the windows of both zones, and finds no difference. The coils of the two zones have load, those of
    # the zone without the option also with its windows open
    from accim.utils.verification import verify_accim_simulation

    from .test_verification import _add_accis, _energyplus, _run_energyplus, _window_surfaces

    building = _add_accis(tmp_path, 'timestep', {'Block1:Zone1': {'hvac_off_with_windows_open': True}},
                          script_type='vrf_mm', output_type='detailed', comfort_standard=[1], category=[2],
                          comfort_mode=[3], hvac_mode=[2], ventilation_control=[2])
    assert f'ApplyHVACoff_{ZONES[0]}' in _programs(building) and f'ApplyHVACoff_{ZONES[1]}' not in _programs(building)
    surfaces = _window_surfaces(building)
    eso, model = _run_energyplus(tmp_path, building, (2, 26), (2, 28))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        result = verify_accim_simulation(str(eso), str(model), eplus_install_dir=str(_energyplus()))
    output = capsys.readouterr().out
    assert '** Severe' not in (tmp_path / 'out' / 'run.err').read_text(errors='replace')
    assert result.empty and result.attrs['compared'] and len(surfaces) == 6
    for window in surfaces:
        [line] = [line for line in output.splitlines() if line.startswith(f"  '{window}' Check2_OpeningFactor")]
        assert int(re.search(r': 0 mismatch\(es\) in (\d+) timesteps; open in (\d+)$', line).group(1)) == 431
    frame = pd.read_csv(tmp_path / 'out' / 'run.csv')
    both = {}
    for zone in ('BLOCK1:ZONE1', 'BLOCK1:ZONE2'):
        opened, loaded = _coils(frame, (zone, 'Opening Factor'), [(zone, 'Heating Coil Heating Rate'),
                                                                  (zone, 'Cooling Coil Total Cooling Rate')])
        assert opened.sum() > 6 and loaded.sum() > 6
        both[zone] = int((opened & loaded).sum())
    assert both['BLOCK1:ZONE1'] == 0 and both['BLOCK1:ZONE2'] > 0
