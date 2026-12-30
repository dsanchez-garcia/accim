"""Tests for comfort standard 24 (INT Sun2026 SET) in ``AddAccis`` (since 2026-12-10, the entry P2 of ``TODO.md``).

Until then, the output IDFs of comfort standard 24 took two steps: ``AddAccis`` with another comfort standard, and
:func:`accim.sim.comfort_hooks.apply_sun2026_setpoints` on each output IDF. Now ``AddAccis(comfort_standard=[24], ...)``
writes them: the ACCIS with the EMS code of the comfort standard (``SetAST_CS24_0``: the static setpoints of the zone,
for the timesteps in which neither the hook nor the feedback of the EMS gives the setpoints), the objects of the hook,
the arguments that the model keeps and, always, the fallback of the EMS, with which the output IDFs also run with
EnergyPlus alone. Its arguments ``tsv_limit``, ``set_offset``, ``ems_relaxation`` and ``ems_slope`` are those of the
hook and of the feedback.

The first tests need no EnergyPlus; those with ``needs_idd`` run ``AddAccis`` on the sample model with the IDD of
EnergyPlus 25.1; and the last ones simulate with EnergyPlus 25.1: the output IDF of comfort standard 24 gives the
results of the model of the two steps (from JPN Aqilah 2025 with its static setpoints, comfort mode 0), digit by digit,
with the EMS backend and with the backend of the Python API with the hook that each model keeps.
"""
import filecmp
import re
import shutil
import subprocess
import warnings

import pandas as pd
import pytest

from accim.sim import comfort_hooks as ch
from accim.sim import standards as st
from accim.sim.ems import hook_arguments as ha
from accim.sim.ems.hook_setpoints import hook_zones
from accim.sim.ems.set_feedback import feedback_zones
from accim.sim.results_size import estimate_simulation_size

from ._optional import pythermalcomfort_models
from .golden_master import runner
from .test_comfort_hooks import EPW, SAMPLE_IDF, ZONES, _energyplus_with_api, needs_energyplus, needs_idd

TITLE = '24 = INT Sun, Brager & Schiavon 2026 (causal SET band)'
#: The name of an output IDF of the sample model with full air-conditioning, by its comfort standard, category and
#: comfort mode
NAME = 'TestModel[CS_{}[CA_{}[CM_{}[HM_0[VC_X[VO_X[MT_X[MW_X[AT_0.1[NS_X.idf'
#: The arguments of the hook that the output IDFs of comfort standard 24 keep with the defaults of AddAccis
KEPT = {'kind': 2, 'tolerance_k': 0.05, 'max_iterations': 20, 'temperature_low': 10, 'temperature_high': 40,
        'tr_mode': 2, 'comfort_mode': 1, 'category': 80, 'tsv_limit': 0.5, 'ems_fallback': 1, 'ems_relaxation': 0.5,
        'ems_slope': 1}
MIXED_MODE = dict(script_type='vrf_mm', hvac_mode=[2], ventilation_control=[0])
WITHOUT_OFFSET = (r'The combinations of \(ComfStand, ComfMod\) \[\(24, 2\)\] need set_offset, the offset of their '
                  r'setpoints from the neutral SET \(K\), so no output IDF has been generated for them\.')


def _add_accis(folder, monkeypatch, record_warnings=False, prepare=None, **arguments):
    """Run ``AddAccis`` on the sample model in ``folder`` (new), with comfort standard 24 (category 80, comfort mode
    1) and full air-conditioning unless ``arguments`` say otherwise; ``prepare`` changes the input IDF first. Return
    the paths of the output IDFs by their names."""
    from accim.sim.accis import AddAccis

    folder.mkdir(parents=True)
    shutil.copy(SAMPLE_IDF, folder / 'TestModel.idf')
    if prepare is not None:
        prepare(folder / 'TestModel.idf')
    monkeypatch.chdir(folder)
    values = dict(script_type='vrf_ac', supply_air_temp_input_method='temperature difference', output_type='standard',
                  output_frequencies=['hourly'], keep_existing_outputs=False, energyplus_version='auto',
                  setpoint_type='temperature', comfort_standard=[24], category=[80], comfort_mode=[1], confirm=True,
                  verbose=False)
    values.update(arguments)
    if record_warnings:
        # The warnings go to the caller, which records them
        AddAccis(**values)
    else:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            AddAccis(**values)
    return {path.name: path for path in sorted(folder.glob('TestModel[[]*.idf'))}


def _user_warnings(caught):
    return [str(warning.message) for warning in caught if warning.category is UserWarning]


def _programs(idf):
    return {p.Name: [str(line).strip() for line in p.fieldvalues[2:]]
            for p in idf.idfobjects['EnergyManagementSystem:Program']}


def _inputs(idf):
    from accim.sim.ems.inputs import input_programs, read_inputs

    return {zone: read_inputs(program) for zone, program in input_programs(idf).items()}


def _set_limits(programs, zone):
    """The SET of the heating and of the cooling setpoint of the feedback of the EMS of a zone, and its slope."""
    pattern = r'set Estimate{}ST = {}_OpT\+\(([0-9.]+)-SET_Pierce_{}\)/([0-9.]+)'
    lines = '\n'.join(programs[f'SetSETFeedback_{zone}'])
    heating, cooling = (re.search(pattern.format(kind, zone, zone), lines) for kind in ('AH', 'AC'))
    assert heating.group(2) == cooling.group(2)
    return float(heating.group(1)), float(cooling.group(1)), float(heating.group(2))


# The EMS code and the combinations ------------------------------------------------------------------------------------

def test_the_ems_code_of_comfort_standard_24_sets_the_static_setpoints():
    from accim.sim.ems import static_setpoints
    from accim.sim.ems.setast import HOOK_COMFORT_MODES, MODULAR_COMFORT_MODES
    from accim.sim.ems.setpoint_lines import SETPOINT_LINES
    from accim.utils import get_setpoint_ems_code, get_setpoint_ems_programs

    # One subprogram, whatever the comfort mode (those of the hook), with the static setpoints of JPN Aqilah 2025
    assert HOOK_COMFORT_MODES == {24: [1, 2]} and 24 not in MODULAR_COMFORT_MODES
    assert [key for key in SETPOINT_LINES if key[0] == 24] == [(24, None)]
    assert list(SETPOINT_LINES[24, None]) == ['set ACST = StaticACST+ACSTtol', 'set AHST = StaticAHST+AHSTtol']
    assert static_setpoints.COMFORT_STANDARDS == {23, 24}
    programs = get_setpoint_ems_programs(24, 80)
    assert list(programs) == ['SetInputData_<zone>', 'SetAppLimits', 'ApplyCAT', 'SetComfTemp', 'SetAST',
                              'SetAST_Master', 'SetAST_CS24_0', 'SetASTnoTol']
    assert programs['SetInputData_<zone>'][:2] == ['set ComfStand = 24', 'set CAT = 80']
    assert programs['SetInputData_<zone>'][-2:] == ['set StaticAHST = 20', 'set StaticACST = 28']
    # Neither applicability limits nor a comfort temperature, nor offsets of the category
    assert programs['SetAppLimits'] == ['if ComfStand == 24', 'set ACSTaul = 50', 'set ACSTall = 50',
                                        'set AHSTaul = 50', 'set AHSTall = 50', 'endif']
    assert programs['ApplyCAT'] == programs['SetComfTemp'] == ['return']
    assert programs['SetAST_Master'][-3:] == ['if (ComfStand == 24)', 'run SetAST_CS24_0', 'endif']
    code = [line for line in programs['SetAST_CS24_0'] if not line.startswith('!')]
    assert code[:3] == ['set ACST = StaticACST+ACSTtol', 'set AHST = StaticAHST+AHSTtol',
                        'set ACSTx2 = ACST*SetpointAcc']
    assert all(len(line) < 100 for lines in programs.values() for line in lines)
    # The comfort mode is not needed (the code does not read it), and the arguments of the zones are those of the
    # other comfort standards
    with_mode = get_setpoint_ems_programs(24, 90, 2, static_heating_setpoint=19, heating_setpoint_minimum=18)
    assert with_mode['SetInputData_<zone>'][:3] == ['set ComfStand = 24', 'set CAT = 90', 'set ComfMod = 2']
    assert with_mode['SetInputData_<zone>'][-3:] == ['set StaticAHST = 19', 'set StaticACST = 28', 'set AHSTmin = 18']
    assert list(with_mode)[-1] == 'ApplySetpointLimits_<zone>'
    assert {name: lines for name, lines in with_mode.items() if 'zone' not in name} == \
        {name: lines for name, lines in programs.items() if 'zone' not in name}
    # The text tells whose the setpoints are
    text = get_setpoint_ems_code(24, 80, 1)
    assert text.split('\n')[1:6] == [
        f'! Comfort standard (ComfStand): {TITLE}',
        '! Category (CAT), of the setpoints of its hook:',
        '!     80 = TSV within +/-0.5, the band of the paper',
        '! Comfort mode (ComfMod), of the setpoints of its hook:',
        '!     1 = SET band: the setpoints whose SET is that of the limits of the band of TSV (19.1 and 28.2 with '
        '+/-0.5)']
    for part in ('! Its setpoints are not those of this code, which reads neither the category nor the comfort mode',
                 'accim.sim.comfort_hooks.Sun2026SetpointHook', 'the programs SetSETFeedback_<zone>',
                 '! Static setpoints: 20.0 for heating and 28.0 for cooling',
                 '! --- SetAST_CS24_0: the setpoints of the timesteps without those of the hook or of the feedback of '
                 'the EMS, and their rounding ---'):
        assert part in text, part
    assert '! Comfort modes (ComfMod), of the setpoints of its hook:' in get_setpoint_ems_code(24, 80)
    for arguments, message in ((dict(category=80, comfort_mode=3),
                                r'comfort_standard 24 has no setpoints with comfort_mode 3 \(valid: \[1, 2\]\)'),
                               (dict(category=80, comfort_mode=0),
                                r'comfort_standard 24 has no setpoints with comfort_mode 0 \(valid: \[1, 2\]\)'),
                               (dict(category=85),
                                r'category 85 is not a category of comfort_standard 24 \(valid: \[80, 90\]\)')):
        with pytest.raises(ValueError, match=message):
            get_setpoint_ems_code(24, **arguments)


def test_the_combinations_of_comfort_standard_24():
    from accim.sim.generation import GenerationArguments, combinations, hook_setpoints_arguments, output_name

    # Its categories and comfort modes; comfort mode 2 needs the offset, and is skipped with a warning without it
    args = GenerationArguments.air_conditioned(comfort_standard=[1, 24], category=[1, 80, 85, 90],
                                               comfort_mode=[0, 1, 2, 3], tsv_limit=0.7, ems_slope=0.9)
    with pytest.warns(UserWarning, match=WITHOUT_OFFSET) as caught:
        found = list(combinations(args))
    assert len(_user_warnings(caught)) == 1
    assert [(c.comfort_standard, c.category, c.comfort_mode) for c in found] == [
        (1, 1, 0), (1, 1, 1), (1, 1, 2), (1, 1, 3), (24, 80, 1), (24, 90, 1)]
    # The arguments of apply_sun2026_setpoints of each output IDF: always with the fallback of the EMS
    assert [hook_setpoints_arguments(args, c) for c in found[:4]] == [None] * 4
    assert [hook_setpoints_arguments(args, c) for c in found[4:]] == [
        dict(comfort_mode=1, category=category, tsv_limit=0.7, set_offset=None, ems_fallback=True, ems_relaxation=None,
             ems_slope=0.9) for category in (80, 90)]
    # With the offset, which comfort mode 1 does not take
    args = GenerationArguments.air_conditioned(comfort_standard=[24], category=[80], comfort_mode=[1, 2], set_offset=3)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        found = list(combinations(args))
    assert [hook_setpoints_arguments(args, c) for c in found] == [
        dict(comfort_mode=1, category=80, tsv_limit=None, set_offset=None, ems_fallback=True, ems_relaxation=None,
             ems_slope=None),
        dict(comfort_mode=2, category=80, tsv_limit=None, set_offset=3, ems_fallback=True, ems_relaxation=None,
             ems_slope=None)]
    assert [output_name('TestModel', c) for c in found] == [NAME.format('INT Sun2026 SET', 80, mode) for mode in (1, 2)]
    # The PMV-based setpoints have no comfort standard
    [pmv] = combinations(args, 'pmv')
    assert hook_setpoints_arguments(args, pmv) is None


def test_the_arguments_of_the_zones_and_comfort_standard_24():
    from accim.sim.generation import (GenerationArguments, combinations, hook_zone_arguments_errors,
                                      zone_arguments_errors)

    zone = dict(comfort_standard=24, category=80, comfort_mode=1, hvac_mode=0, ventilation_control=0)
    assert zone_arguments_errors(zone, mixed_mode=False) == []
    assert zone_arguments_errors(dict(zone, category=85, comfort_mode=3), mixed_mode=False) == [
        'category 85 is not a category of comfort_standard 24 (valid: [80, 90])',
        'comfort_mode 3 is not a comfort mode of comfort_standard 24 (valid: [1, 2])']
    args = GenerationArguments.air_conditioned(comfort_standard=[1, 24], category=[1, 80], comfort_mode=[1])
    european, sun = combinations(args)
    # In the output IDFs of comfort standard 24, all the zones have it, with its category and comfort mode
    assert hook_zone_arguments_errors(sun, {}) == []
    assert hook_zone_arguments_errors(sun, dict(category=80, setpoint_tolerance=0.3, heating_setpoint_minimum=18)) == []
    reason = (f'the hook of comfort standard 24 ({TITLE}) sets the setpoints of all the zones of the model, with one '
              f'category and one comfort mode: the zone cannot have another {{}} in the output IDFs of that comfort '
              f'standard')
    assert hook_zone_arguments_errors(sun, dict(comfort_standard=1, category=1, comfort_mode=1)) == [
        reason.format('comfort_standard, category')]
    assert hook_zone_arguments_errors(sun, dict(comfort_mode=2)) == [reason.format('comfort_mode')]
    # And in the other output IDFs, no zone has it
    assert hook_zone_arguments_errors(european, dict(comfort_standard=2, category=80)) == []
    assert hook_zone_arguments_errors(european, dict(comfort_standard=24, category=80, comfort_mode=1)) == [
        f'comfort standard 24 ({TITLE}) cannot be that of some zones only: its hook sets the setpoints of all the '
        f'zones of the model (give it in comfort_standard)']
    [pmv] = combinations(args, 'pmv')
    assert hook_zone_arguments_errors(pmv, dict(comfort_standard=24)) == []


def test_compute_setpoints_needs_the_setpoints_of_the_hook_of_comfort_standard_24():
    from accim.sim.preview import compute_setpoints

    with pytest.raises(ValueError, match=r'compute_setpoints cannot calculate the setpoints of comfort standard 24 '
                                         r'\(.*\) from the weather file: they are those of its hook, which depend on '
                                         r'the conditions of each zone and of its occupants in the simulation \(give '
                                         r'them in hook_setpoints, as accim\.utils\.verification\.'
                                         r'verify_accim_simulation does\)\.'):
        compute_setpoints(EPW, 24, 80, 1)
    # With them: those of the hook where it gives them, and the static setpoints of the zone in the other timesteps
    result = compute_setpoints(EPW, 24, 80, 1, frequency='timestep', start_date='15/07', static_heating_setpoint=19,
                               setpoint_tolerance=0.2, hook_setpoints=[None, (19.5, 27.5), None])
    assert result['AHSTnoTol'].head(4).tolist() == pytest.approx([19, 19.5, 19, 19])
    assert result['ACSTnoTol'].head(4).tolist() == pytest.approx([28, 27.5, 28, 28])
    assert result['AHST'].head(4).tolist() == pytest.approx([19.2, 19.7, 19.2, 19.2])
    assert (result['AHSTnoTol'].iloc[4:] == 19).all() and (result['ACSTnoTol'].iloc[4:] == 28).all()
    # Neither a comfort temperature nor applicability limits
    assert result['ComfTemp'].isna().all() and (result['applicable'] == 0).all()


# AddAccis -------------------------------------------------------------------------------------------------------------

@needs_idd
def test_add_accis_with_comfort_standard_24_in_full_air_conditioning(tmp_path, monkeypatch, capsys):
    from accim.sim.accis import load_idf

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        written = _add_accis(tmp_path / 'sun', monkeypatch, record_warnings=True, comfort_mode=[1, 2])
    # Comfort mode 2 gives no output IDF without its offset
    [message] = _user_warnings(caught)
    assert re.fullmatch(WITHOUT_OFFSET, message)
    assert list(written) == [NAME.format('INT Sun2026 SET', 80, 1)]
    output = capsys.readouterr().out
    idf = load_idf(written[NAME.format('INT Sun2026 SET', 80, 1)])
    # The size of the results counts the outputs of the hook and of the feedback of the EMS (the SET, the causal TSV and
    # the conditions of each zone): since 2026-12-29, before which a note said that it did not
    size = estimate_simulation_size(idf)
    assert f'    TestModel (1 output IDF): {size.describe()}; {size.describe_series()}' in output
    assert 'does not count' not in output
    # The inputs of the zones: the comfort standard, the category and the comfort mode of the hook, and the static
    # setpoints of the timesteps without its setpoints
    inputs = _inputs(idf)
    assert sorted(inputs) == ZONES
    for zone in ZONES:
        assert {name: inputs[zone][name] for name in ('ComfStand', 'CAT', 'ComfMod', 'StaticAHST', 'StaticACST')} == \
            {'ComfStand': 24, 'CAT': 80, 'ComfMod': 1, 'StaticAHST': 20, 'StaticACST': 28}
    # The EMS code of the comfort standard, and no other
    programs = _programs(idf)
    assert [name for name in programs if name.startswith('SetAST_CS')] == ['SetAST_CS24_0']
    assert programs['SetAST_Master'][-3:] == ['if (ComfStand == 24)', 'run SetAST_CS24_0', 'endif']
    assert programs['SetAST_CS24_0'][:2] == ['set ACST = StaticACST+ACSTtol', 'set AHST = StaticAHST+AHSTtol']
    assert programs['SetAppLimits'] == ['if ComfStand == 24', 'set ACSTaul = 50', 'set ACSTall = 50',
                                        'set AHSTaul = 50', 'set AHSTall = 50', 'endif']
    assert programs['ApplyCAT'] == programs['SetComfTemp'] == ['return']
    assert all(programs[f'CountHours_{zone}'][0] == 'if ComfStand == 24' for zone in ZONES)
    # The objects of the hook and of the feedback of the EMS, which give the setpoints to the ACCIS right after SetAST
    assert sorted(hook_zones(idf)) == sorted(feedback_zones(idf)) == ZONES
    for zone in ZONES:
        run = programs[f'RunACCIS_{zone}']
        start = run.index('run SetAST')
        assert run[start:start + 4] == ['run SetAST', f'run SetSETFeedback_{zone}', f'run ApplyHookSetpoints_{zone}',
                                        'run SetASTnoTol']
        # The band of the paper: TSV within ±0.5, the SET from 19.1 to 28.2 °C
        assert _set_limits(programs, zone) == pytest.approx((2.1 / 0.11, 3.1 / 0.11, 1.0))
        assert f'ApplyHookVST_{zone}' not in programs
    assert 'InitHookSetpoints' in programs
    assert all('Pierce' in people.fieldvalues for people in idf.idfobjects['People'])
    # The arguments of the hook, which the model keeps: the simulations make it again
    assert ha.hook_arguments(idf) == KEPT
    hook = ch.hook_from_file(written[NAME.format('INT Sun2026 SET', 80, 1)])
    assert isinstance(hook, ch.Sun2026SetpointHook) and sorted(hook.zones) == ZONES
    assert (hook.comfort_standard, hook.comfort_mode, hook.category, hook.tsv_limit, hook.set_offset, hook.tr_mode) \
        == (24, 1, 80, 0.5, None, 'zone')
    # Without comfort standard 24, the size of the results has not those outputs
    [european] = _add_accis(tmp_path / 'european', monkeypatch, comfort_standard=[1], category=[1]).values()
    assert size.series['hourly'] - estimate_simulation_size(load_idf(european)).series['hourly'] == 36


@needs_idd
def test_add_accis_with_comfort_standard_24_in_mixed_mode_and_its_arguments(tmp_path, monkeypatch):
    from accim.sim.accis import load_idf

    shared = dict(MIXED_MODE, category=[1, 80], comfort_mode=[1, 2], static_heating_setpoint=19,
                  heating_setpoint_minimum=18)
    reference = _add_accis(tmp_path / 'reference', monkeypatch, comfort_standard=[1], **shared)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        written = _add_accis(tmp_path / 'sun', monkeypatch, record_warnings=True, comfort_standard=[1, 24],
                             tsv_limit=0.7, set_offset=3, ems_relaxation=0.4, ems_slope=0.9, **shared)
    # The output IDFs of the other comfort standards do not change
    assert len(reference) == 2 and set(reference) < set(written)
    for name, path in reference.items():
        assert filecmp.cmp(path, written[name], shallow=False), name
    names = [name for name in written if name not in reference]
    assert [name.split('[')[1:5] for name in names] == [['CS_INT Sun2026 SET', 'CA_80', 'CM_1', 'HM_2'],
                                                        ['CS_INT Sun2026 SET', 'CA_80', 'CM_2', 'HM_2']]
    # The band of TSV ±0.7 is an extrapolation of the paper: each output IDF of comfort standard 24 says so
    extrapolated = [message for message in _user_warnings(caught) if message.startswith('tsv_limit = 0.7 is a linear '
                                                                                        'extrapolation')]
    assert len(extrapolated) == 2
    for name, comfort_mode in zip(names, (1, 2)):
        idf = load_idf(written[name])
        expected = dict(KEPT, comfort_mode=comfort_mode, tsv_limit=0.7, ems_relaxation=0.4, ems_slope=0.9)
        if comfort_mode == 2:
            # The offset is that of comfort mode 2 only: between the comfort mode and the category in the program
            expected['set_offset'] = 3
        assert ha.hook_arguments(idf) == expected
        inputs = _inputs(idf)
        programs = _programs(idf)
        for zone in ZONES:
            assert {name_: inputs[zone][name_] for name_ in ('ComfStand', 'CAT', 'ComfMod', 'HVACmode', 'StaticAHST',
                                                              'StaticACST', 'AHSTmin')} == \
                {'ComfStand': 24, 'CAT': 80, 'ComfMod': comfort_mode, 'HVACmode': 2, 'StaticAHST': 19,
                 'StaticACST': 28, 'AHSTmin': 18}
            # Comfort mode 1: the SET of TSV ±0.7; comfort mode 2: the neutral SET ± 3 K; and the slope of the feedback
            low, high = ((2.6 - 0.7) / 0.11, (2.6 + 0.7) / 0.11) if comfort_mode == 1 else (20.6, 26.6)
            assert _set_limits(programs, zone) == pytest.approx((low, high, 0.9), abs=0.05)
            feedback = '\n'.join(programs[f'SetSETFeedback_{zone}'])
            assert f'HookACST_{zone}+0.4*(EstimateACST-HookACST_{zone})' in feedback
            # In mixed mode, the ventilation setpoint follows the setpoints of the hook
            run = programs[f'RunACCIS_{zone}']
            assert run[run.index('run SetVST') + 1] == f'run ApplyHookVST_{zone}'
            assert f'run ApplySetpointLimits_{zone}' in run
        assert [name_ for name_ in programs if name_.startswith('SetAST_CS')] == ['SetAST_CS24_0']
    # The output IDFs of INT EN16798 have neither the hook nor its arguments
    for path in reference.values():
        idf = load_idf(written[path.name])
        assert hook_zones(idf) == [] and ha.hook_arguments(idf) is None


PROGRAM = 'ENERGYMANAGEMENTSYSTEM:PROGRAM'


def _objects(path):
    """The fields of the objects of an IDF file by their class (in upper case) and name (the golden master's
    ``idf_objects``), with their numbers as numbers (the wide ones are written with all their digits in one file and
    as Python writes them in the other)."""
    def value(field):
        try:
            return float(field)
        except ValueError:
            return field

    found = {}
    for fields in runner.idf_objects(path.read_text(encoding='latin-1')):
        key = (fields[0].upper(), fields[1] if len(fields) > 1 else '')
        found.setdefault(key, []).append([value(field) for field in fields[1:]])
    return found


def _two_steps(folder, monkeypatch, **arguments):
    """The model of the two steps: the output IDF of ``AddAccis`` with JPN Aqilah 2025 and its static setpoints
    (comfort standard 23, category 80, comfort mode 0), prepared for comfort standard 24 with the fallback of the EMS
    and written with all the digits of its numbers, as ``AddAccis`` writes; return its path."""
    from accim.sim.accis import load_idf, numbers_with_all_digits

    [base] = _add_accis(folder, monkeypatch, comfort_standard=[23], comfort_mode=[0], **arguments).values()
    idf = load_idf(base)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        ch.apply_sun2026_setpoints(idf, ems_fallback=True)
    with numbers_with_all_digits():
        idf.saveas(str(folder / 'two.idf'))
    base.unlink()
    return folder / 'two.idf'


@needs_idd
@pytest.mark.parametrize('script_type', ['vrf_ac', 'vrf_mm'])
def test_the_output_idf_of_comfort_standard_24_is_the_model_of_the_two_steps(tmp_path, monkeypatch, script_type):
    # What AddAccis writes for comfort standard 24 is what apply_sun2026_setpoints makes of an output IDF of another
    # comfort standard, but for the EMS code of the comfort standard of the zones: here, JPN Aqilah 2025 with its
    # static setpoints (comfort mode 0), which are the setpoints of comfort standard 24 without its hook
    arguments = MIXED_MODE if script_type == 'vrf_mm' else {}
    [sun] = _add_accis(tmp_path / 'sun', monkeypatch, **arguments).values()
    two = _two_steps(tmp_path / 'two', monkeypatch, **arguments)
    first, second = _objects(sun), _objects(two)
    # The same objects in the same order, but for the subprograms of the setpoints of each comfort standard
    assert sorted(set(first) - set(second)) == [(PROGRAM, 'SetAST_CS24_0')]
    assert sorted(set(second) - set(first)) == [(PROGRAM, 'SetAST_CS23_0'), (PROGRAM, 'SetAST_CS23_1')]
    common = [key for key in first if key in second]
    assert common == [key for key in second if key in first]
    # And those that differ are the programs with the code of the comfort standard (in mixed mode, also that of the
    # ventilation setpoint, with a branch of JPN Aqilah 2025), and the inputs of the zones
    different = sorted(name for (_, name) in (key for key in common if first[key] != second[key]))
    assert different == sorted(['ApplyCAT', 'SetAST_Master', 'SetAppLimits', 'SetComfTemp',
                                *(['SetVST'] if script_type == 'vrf_mm' else []),
                                *(f'CountHours_{zone}' for zone in ZONES),
                                *(f'SetInputData_{zone}' for zone in ZONES)])
    if script_type == 'vrf_mm':
        # Without the setpoints of the hook, the ventilation setpoint of comfort standard 24 is the mean of the static
        # setpoints of the zone: the branch of the comfort standards without one of their own, out of their limits
        # (those of comfort standard 24 are 50)
        [ventilation] = first[PROGRAM, 'SetVST']
        assert not any('ComfStand == 24' in line for line in ventilation)
        assert ventilation[-10:] == [
            'else', 'if (PMOT >= AHSTall) && (PMOT <= ACSTaul)', 'set VST = ComfTemp+VSToffset', 'else',
            'set VST = (roundedACST+roundedAHST)/2+VSToffset', 'endif', 'endif',
            'elseif (VentCtrl == 1) || (VentCtrl==3)', 'set VST = roundedAHST+VSToffset', 'endif']
    for zone in ZONES:
        [ours], [theirs] = first[PROGRAM, f'SetInputData_{zone}'], second[PROGRAM, f'SetInputData_{zone}']
        assert [(a, b) for a, b in zip(ours, theirs) if a != b] == [('set ComfStand = 24', 'set ComfStand = 23'),
                                                                    ('set ComfMod = 1', 'set ComfMod = 0')]


@needs_idd
def test_the_arguments_of_comfort_standard_24_are_checked_before_any_output_idf_is_written(tmp_path, monkeypatch):
    from accim.sim.accis import load_idf

    def no_air_velocity(path):
        idf = load_idf(path)
        for people in idf.idfobjects['People']:
            people.Air_Velocity_Schedule_Name = ''
        idf.save()

    cases = [
        (dict(tsv_limit=0.6), r'tsv_limit must be 0\.5 \(the band of Sun, Brager & Schiavon, 2026\) or one of '
                              r'\[0\.7, 1\.0\] \(extrapolated\), not 0\.6\.'),
        (dict(set_offset=0, comfort_mode=[1, 2]), r'set_offset must be greater than 0, not 0\.'),
        (dict(set_offset='2'), r"set_offset must be a number, not '2'\."),
        (dict(ems_relaxation=1.5), r'ems_relaxation must be greater than 0 and not greater than 1, not 1\.5\.'),
        (dict(ems_slope=0), r'ems_slope must be greater than 0, not 0\.0\.'),
        # They are checked without comfort standard 24 too
        (dict(comfort_standard=[1], category=[1], ems_slope=-1), r'ems_slope must be greater than 0, not -1\.0\.'),
        # The zones of an output IDF of comfort standard 24 all have it, and those of the other output IDFs do not
        (dict(zone_arguments={'Block1:Zone1': {'comfort_standard': 1, 'category': 1, 'comfort_mode': 1}}),
         r'zone Block1_Zone1 of TestModel, in TestModel\[CS_INT Sun2026 SET\[CA_80\[CM_1\[.*\.idf: the hook of comfort '
         r'standard 24 \(.*\) sets the setpoints of all the zones of the model, with one category and one comfort '
         r'mode: the zone cannot have another comfort_standard, category in the output IDFs of that comfort standard'),
        (dict(comfort_standard=[1], category=[1],
              zone_arguments={'Block1:Zone1': {'comfort_standard': 24, 'category': 80, 'comfort_mode': 1}}),
         r'zone Block1_Zone1 of TestModel, in TestModel\[CS_INT EN16798\[CA_1\[CM_1\[.*\.idf: comfort standard 24 '
         r'\(.*\) cannot be that of some zones only: its hook sets the setpoints of all the zones of the model \(give '
         r'it in comfort_standard\)'),
    ]
    for number, (arguments, message) in enumerate(cases):
        folder = tmp_path / f'case{number}'
        with pytest.raises(ValueError, match=message):
            _add_accis(folder, monkeypatch, **arguments)
        assert sorted(path.name for path in folder.iterdir()) == ['TestModel.idf'], arguments
    # A model that the hook cannot run (its People objects have no air velocity schedule): no output IDF is written,
    # nor those of the other comfort standards of the call
    with pytest.raises(ValueError, match=rf'The output IDFs of comfort standard 24 \({re.escape(TITLE)}\) cannot be '
                                         r'written for TestModel: The People objects of the zone Block1_Zone[12] have '
                                         r'no Air Velocity Schedule Name, which the Pierce model and the hook of the '
                                         r'SET need\.'):
        _add_accis(tmp_path / 'people', monkeypatch, prepare=no_air_velocity, comfort_standard=[1, 24],
                   category=[1, 80])
    assert sorted(path.name for path in (tmp_path / 'people').iterdir()) == ['TestModel.idf']
    # The arguments of a zone that do not change its comfort standard, category or comfort mode are those of the zone
    written = _add_accis(tmp_path / 'zone', monkeypatch, zone_arguments={
        'Block1:Zone1': {'category': 80, 'setpoint_tolerance': 0.3, 'static_heating_setpoint': 18}})
    [path] = written.values()
    inputs = _inputs(load_idf(path))
    assert (inputs['Block1_Zone1']['AHSTtol'], inputs['Block1_Zone1']['StaticAHST']) == (0.3, 18)
    assert (inputs['Block1_Zone2']['AHSTtol'], inputs['Block1_Zone2']['StaticAHST']) == (0.1, 20)


@needs_idd
def test_add_accis_warns_of_the_arguments_of_comfort_standard_24_that_it_does_not_use(tmp_path, monkeypatch):
    def warned(folder, **arguments):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            written = _add_accis(tmp_path / folder, monkeypatch, record_warnings=True, **arguments)
        return written, _user_warnings(caught)

    unused = (f'{{}}: arguments of the output IDFs of comfort standard 24 ({TITLE}), which is not among those of this '
              f'call: they are not used.')
    # Without comfort standard 24 among those of the call, and with the PMV-based setpoints
    written, messages = warned('european', comfort_standard=[1], category=[1], tsv_limit=0.7, set_offset=2)
    assert len(written) == 1 and messages == [unused.format('tsv_limit, set_offset')]
    written, messages = warned('pmv', setpoint_type='pmv', ems_relaxation=0.4, ems_slope=0.9)
    assert len(written) == 1 and messages == [unused.format('ems_relaxation, ems_slope')]
    # The offset without comfort mode 2
    written, messages = warned('offset', set_offset=2)
    assert len(written) == 1 and messages == [
        "set_offset is the offset of comfort mode 2 ('SET neutral +/- offset') of comfort standard 24 (INT Sun2026 "
        "SET), which is not among the comfort modes of this call: it is not used."]
    # Comfort mode 2 alone without its offset: no output IDF, and the warning that says why
    written, messages = warned('mode2', comfort_mode=[2])
    assert written == {} and len(messages) == 1 and re.fullmatch(WITHOUT_OFFSET, messages[0])
    # With all of them used, no warning
    written, messages = warned('used', comfort_mode=[1, 2], set_offset=2, ems_relaxation=0.4, ems_slope=0.9)
    assert len(written) == 2 and messages == []


# modify_accis, modify_set_setpoints and the parameters of the ACCIS ---------------------------------------------------

@needs_idd
def test_modify_accis_and_comfort_standard_24(tmp_path, monkeypatch):
    from accim.sim.accis import load_idf, modify_accis

    [path] = _add_accis(tmp_path / 'sun', monkeypatch).values()
    sun = load_idf(path)
    before = sun.idfstr()
    # The category and the comfort mode of its zones are those of the hook
    for arguments, message in (
            (dict(category=90), r'The category of the zone Block1_Zone[12], of comfort standard 24 \(.*\), is that of '
                                r'its hook: change it with accim\.sim\.comfort_hooks\.modify_set_setpoints, which '
                                r'also sets it in the zone\.'),
            (dict(comfort_mode=2), r'The comfort mode of the zone Block1_Zone[12], of comfort standard 24 \(.*\), is '
                                   r'that of its hook: change it with accim\.sim\.comfort_hooks\.modify_set_setpoints'),
            (dict(category=90, comfort_mode=2),
             r'The category and the comfort mode of the zone Block1_Zone[12], of comfort standard 24 \(.*\), are those '
             r'of its hook: change them with accim\.sim\.comfort_hooks\.modify_set_setpoints, which also sets them in '
             r'the zone\.'),
            (dict(zone_arguments={'Block1:Zone1': {'category': 90}}),
             r'The category of the zone Block1_Zone1, of comfort standard 24')):
        with pytest.raises(ValueError, match=message):
            modify_accis(sun, **arguments)
        assert sun.idfstr() == before, arguments
    # The other arguments of the zones are those of the other comfort standards (also with the same values)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        modify_accis(sun, comfort_standard=24, category=80, comfort_mode=1, setpoint_tolerance=0.3,
                     static_cooling_setpoint=27, zone_arguments={'Block1:Zone1': {'heating_setpoint_minimum': 18}})
    inputs = _inputs(sun)
    assert [(inputs[zone]['ComfStand'], inputs[zone]['ACSTtol'], inputs[zone]['StaticACST']) for zone in ZONES] == \
        [(24, -0.3, 27)] * 2
    assert inputs['Block1_Zone1']['AHSTmin'] == 18 and 'AHSTmin' not in inputs['Block1_Zone2']
    assert ha.hook_arguments(sun) == KEPT
    # modify_set_setpoints changes the comfort mode and the category of the hook, and sets them in the zones
    ch.modify_set_setpoints(sun, comfort_mode=2, set_offset=2.5, category=90)
    inputs = _inputs(sun)
    assert [(inputs[zone]['ComfStand'], inputs[zone]['CAT'], inputs[zone]['ComfMod']) for zone in ZONES] == \
        [(24, 90, 2)] * 2
    assert ha.hook_arguments(sun) == dict(KEPT, comfort_mode=2, set_offset=2.5, category=90)
    assert _set_limits(_programs(sun), 'Block1_Zone1') == pytest.approx((23.6 - 2.5, 23.6 + 2.5, 1.0))
    # A model without the objects of its hook cannot get comfort standard 24: AddAccis writes it
    [other] = _add_accis(tmp_path / 'european', monkeypatch, comfort_standard=[1], category=[1]).values()
    european = load_idf(other)
    before = european.idfstr()
    reason = st.hook_comfort_standard_error(24)
    assert reason == (f'comfort standard 24 ({TITLE}) needs the objects of the hook of the backend of the Python API '
                      f'of EnergyPlus that sets its setpoints and of the feedback of the EMS that follows them '
                      f'(ems_fallback=True): generate the model with AddAccis (comfort_standard=[24]), or with another '
                      f'comfort standard and prepare it with accim.sim.comfort_hooks.apply_sun2026_setpoints')
    for arguments in (dict(comfort_standard=24, category=80, comfort_mode=1),
                      dict(zone_arguments={'Block1:Zone1': {'comfort_standard': 24, 'category': 80,
                                                            'comfort_mode': 1}})):
        with pytest.raises(ValueError, match=r'modify_accis cannot give comfort standard 24 to the zone '
                                             rf'Block1_Zone[12]: {re.escape(reason)}\.'):
            modify_accis(european, **arguments)
        assert european.idfstr() == before
    # The zones of a model of comfort standard 24 can get another comfort standard: the model keeps the objects of its
    # hook, whose setpoints replace those of the comfort standard of the zones (as after apply_sun2026_setpoints)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        modify_accis(sun, comfort_standard=1, category=2, comfort_mode=3)
    inputs = _inputs(sun)
    assert [(inputs[zone]['ComfStand'], inputs[zone]['CAT'], inputs[zone]['ComfMod']) for zone in ZONES] == \
        [(1, 2, 3)] * 2
    assert sorted(hook_zones(sun)) == ZONES and ha.hook_arguments(sun)['kind'] == 2
    assert sorted(name for name in _programs(sun) if name.startswith('SetAST_CS')) == ['SetAST_CS1_0', 'SetAST_CS1_1',
                                                                                       'SetAST_CS24_0']


@needs_idd
def test_the_parameters_of_the_accis_and_comfort_standard_24(tmp_path, monkeypatch):
    pytest.importorskip('besos')
    from accim.parametric_and_optimisation.funcs_for_besos import param_accis
    from accim.sim.accis import load_idf

    written = _add_accis(tmp_path / 'models', monkeypatch, comfort_standard=[1, 24], category=[1, 80])
    european = load_idf(written[NAME.format('INT EN16798', 1, 1)])
    sun = load_idf(written[NAME.format('INT Sun2026 SET', 80, 1)])
    # The parameter of the comfort standard cannot give it to a model without the objects of its hook
    before = european.idfstr()
    with pytest.raises(ValueError, match=r"The parameter of the comfort standard cannot give comfort standard 24 to a "
                                         r"model: comfort standard 24 \(.*\) needs the objects of the hook .* \(in the "
                                         r"parametric module, with the parameters type 'sun2026 setpoints'\)\."):
        param_accis.modify_ComfStand(european, 24)
    assert european.idfstr() == before
    # A model whose zones have it keeps it, with the category and the comfort mode of its hook
    before = sun.idfstr()
    param_accis.modify_ComfStand(sun, 24)
    param_accis.modify_CAT(sun, 80)
    param_accis.modify_ComfMod(sun, 1)
    assert sun.idfstr() == before
    for modifier, value, name, what in ((param_accis.modify_CAT, 90, 'category', 'category'),
                                        (param_accis.modify_ComfMod, 2, 'comfort_mode', 'comfort mode')):
        with pytest.raises(ValueError, match=rf'The parameter {name} cannot change the {what} of the zone '
                                             r'Block1_Zone[12], of comfort standard 24 \(.*\): it is that of its hook, '
                                             r'which accim\.sim\.comfort_hooks\.modify_set_setpoints changes\.'):
            modifier(sun, value)
        assert sun.idfstr() == before
    # The static setpoints of the timesteps without those of the hook are parameters, as those of JPN Aqilah 2025
    param_accis.modify_StaticAHST(sun, 18.5)
    assert [_inputs(sun)[zone]['StaticAHST'] for zone in ZONES] == [18.5, 18.5]


# EnergyPlus -----------------------------------------------------------------------------------------------------------

#: The outputs that depend on the comfort standard of the zones, the only ones in which the output IDF of comfort
#: standard 24 and the model of the two steps differ: the comfort temperature (JPN Aqilah 2025 has one), the inputs
#: and the applicability limits that the ACCIS reports, and the hours that those limits split
STANDARD_OUTPUTS = ('EMS:Comfort Temperature', 'EMS:z_test_', 'EMS:Comfortable Hours_Applicability_',
                    'EMS:Discomfortable Applicable ', 'EMS:Discomfortable Non Applicable ')


def _simulation_models(folder, monkeypatch, month=7, **arguments):
    """The output IDF of comfort standard 24 and the model of the two steps of the sample model from 15 to 17 July (or
    of another month), with the outputs at timestep frequency; return their paths."""
    from accim.sim.accis import load_idf

    def three_days(path):
        idf = load_idf(path)
        run_period = idf.idfobjects['RunPeriod'][0]
        run_period.Begin_Month, run_period.Begin_Day_of_Month = month, 15
        run_period.End_Month, run_period.End_Day_of_Month = month, 17
        idf.save()

    arguments = dict(arguments, prepare=three_days, output_frequencies=['timestep'])
    [sun] = _add_accis(folder / 'sun', monkeypatch, **arguments).values()
    two = _two_steps(folder / 'two', monkeypatch, **arguments)
    return sun, two


def _run_energyplus(model, folder):
    energyplus = _energyplus_with_api() / 'energyplus.exe'
    result = subprocess.run([str(energyplus), '-d', str(folder), '-p', 'run', '-s', 'C', '-r', '-x', '-w', str(EPW),
                             str(model)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout[-3000:]
    return pd.read_csv(folder / 'run.csv')


def _assert_the_same_but_for_the_standard(sun, two):
    """The results of the output IDF of comfort standard 24 are those of the model of the two steps, digit by digit,
    but for the outputs that depend on the comfort standard of the zones."""
    assert list(sun.columns) == list(two.columns) and len(sun) == len(two) == 3 * 24 * 6
    different = [column for column in sun.columns if not sun[column].equals(two[column])]
    assert different and all(column.startswith(STANDARD_OUTPUTS) for column in different), different
    same = [column for column in sun.columns if column not in different]
    pd.testing.assert_frame_equal(sun[same], two[same], check_exact=True)
    # Comfort standard 24 has no comfort temperature, and its hours are those without applicability limits (as those
    # of the comfort standards with static setpoints only: all of them are 'non applicable')
    for zone in ZONES:
        assert (sun[next(c for c in sun.columns if c.startswith(f'EMS:Comfort Temperature_{zone} ['))] == 0).all()
        assert (sun[next(c for c in sun.columns
                         if c.startswith(f'EMS:Comfortable Hours_Applicability_{zone} ['))] == 0).all()
        for kind in ('Cooling', 'Heating'):
            name = next(c for c in sun.columns
                        if c.startswith(f'EMS:Adaptive {kind} Setpoint Temperature_No Tolerance_{zone} ['))
            assert name in same


@needs_energyplus
def test_comfort_standard_24_of_add_accis_in_energyplus(tmp_path, monkeypatch, capsys):
    # Measured on 2026-12-10 (EnergyPlus 25.1, pythermalcomfort 4.8.1; the sample model in Seville with full
    # air-conditioning, 15 to 17 July): the output IDF of AddAccis with comfort standard 24 gives the results of the
    # model of the two steps, digit by digit but for the 17 outputs that depend on the comfort standard of the zones,
    # with the EMS backend (the feedback of the EMS) and with the backend of the API with the hook that each model
    # keeps; run_ep runs it with the EMS backend without an error or a warning; and check 4 of verify_accim_simulation
    # calculates the setpoints of its hook again, with the outputs that the sensors of the hook read
    from accim.run import run_ep
    from accim.sim.accis import load_idf, numbers_with_all_digits
    from accim.sim.ems.hook_setpoints import MissingHookWarning
    from accim.sim.energyplus_api import run_simulations
    from accim.utils.verification import verify_accim_simulation

    pythermalcomfort_models()
    sun, two = _simulation_models(tmp_path, monkeypatch)
    # The first timestep has the static setpoints of the zones (20 and 28 °C), then those of the feedback of the EMS
    ems = _run_energyplus(sun, tmp_path / 'sun_ems')
    _assert_the_same_but_for_the_standard(ems, _run_energyplus(two, tmp_path / 'two_ems'))
    for zone in ZONES:
        for kind, static in (('Cooling', 28.0), ('Heating', 20.0)):
            setpoints = ems[next(c for c in ems.columns
                                 if c.startswith(f'EMS:Adaptive {kind} Setpoint Temperature_No Tolerance_{zone} ['))]
            assert setpoints.iloc[0] == static and (setpoints.iloc[1:] != static).all()
    # run_ep runs the output IDF with the EMS backend (the folder of the output IDF is the working folder)
    shutil.copy(EPW, sun.parent / 'Seville.epw')
    monkeypatch.chdir(sun.parent)
    with warnings.catch_warnings():
        warnings.simplefilter('error', category=UserWarning)
        run_ep(only_accim_idfs=True, confirm=True, energyplus_version='auto', processes=0)
    pd.testing.assert_frame_equal(pd.read_csv(sun.parent / f'{sun.stem}[Seville.csv'), ems, check_exact=True)
    # The backend of the API with the hook that each model keeps, and the output IDF with the outputs that the sensors
    # of its hook read (those that check 4 needs): each simulation in its own process
    idf = load_idf(sun)
    ch.add_people_input_outputs(idf)
    with numbers_with_all_digits():
        idf.saveas(str(tmp_path / 'checked.idf'))
    jobs = [(path, EPW, {'output_directory': tmp_path / name, 'output_prefix': 'run', 'kept_hook': True})
            for name, path in (('sun_api', sun), ('two_api', two), ('checked_api', tmp_path / 'checked.idf'))]
    with warnings.catch_warnings():
        warnings.simplefilter('error', category=MissingHookWarning)
        results = run_simulations(jobs, processes=3)
    for result in results:
        assert result.success, result.error
    api = pd.read_csv(tmp_path / 'sun_api' / 'run.csv')
    _assert_the_same_but_for_the_standard(api, pd.read_csv(tmp_path / 'two_api' / 'run.csv'))
    # The hook ran (the relative humidity that it read), and its setpoints are not those of the feedback
    rows = slice(144, None)
    for zone in ZONES:
        assert (api[next(c for c in api.columns if c.startswith(f'EMS:HookRH_{zone} ['))].iloc[1:] > 0).all()
        assert (ems[next(c for c in ems.columns if c.startswith(f'EMS:HookRH_{zone} ['))] == 0).all()
        name = next(c for c in ems.columns
                    if c.startswith(f'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_{zone} ['))
        assert 0.05 < (ems[name] - api[name]).iloc[rows].mean() < 0.4
    capsys.readouterr()
    # Check 4: with the EMS backend the setpoints are those of the feedback, which it does not check; with the hook,
    # they are those of the hook that the model keeps, calculated again
    mismatches = verify_accim_simulation(str(tmp_path / 'sun_ems' / 'run.eso'), str(sun), epw=str(EPW))
    output = capsys.readouterr().out
    assert len(mismatches) == 0
    for zone in ZONES:
        assert (f"'{zone}': not checked (no hook ran in the simulation, in which the output of the relative humidity "
                f"that it reads is 0: the setpoints are those of the fallback of the EMS, SetSETFeedback_{zone}).") \
            in output
    mismatches = verify_accim_simulation(str(tmp_path / 'checked_api' / 'run.eso'), str(tmp_path / 'checked.idf'),
                                         epw=str(EPW))
    output = capsys.readouterr().out
    assert len(mismatches) == 0
    for zone in ZONES:
        assert f"'{zone}': the setpoints of the hook that the model keeps (Sun2026SetpointHook), calculated again" \
            in output
        for check in ('Check4_ACST', 'Check4_AHST', 'Check4_ACSTnoTol', 'Check4_AHSTnoTol', 'Check4_ComfTemp'):
            assert re.search(rf"'{zone}' {check} \(.*\): 0 mismatch\(es\) in 432 timesteps", output), (zone, check)
        for check in ('Check4_SET', 'Check4_TSV_causal', 'Check4_HoursInCausalBand'):
            assert re.search(rf"'{zone}' {check} \(.*\): 0 mismatch\(es\) in 431 timesteps", output), (zone, check)


@needs_energyplus
def test_comfort_standard_24_of_add_accis_in_mixed_mode_in_energyplus(tmp_path, monkeypatch):
    # Measured on 2026-12-10 (as the test above, in mixed mode, from 15 to 17 May): with the EMS backend, the output
    # IDF of AddAccis with comfort standard 24 gives the results of the model of the two steps, digit by digit but for
    # the outputs that depend on the comfort standard of the zones (the ventilation setpoint follows the setpoints of
    # the feedback in both), with the windows of each zone open in 106 and 118 of the 432 timesteps
    sun, two = _simulation_models(tmp_path, monkeypatch, month=5, **MIXED_MODE)
    ems = _run_energyplus(sun, tmp_path / 'sun_ems')
    _assert_the_same_but_for_the_standard(ems, _run_energyplus(two, tmp_path / 'two_ems'))
    opening = [c for c in ems.columns if 'AFN Surface Venting Window or Door Opening Factor' in c]
    assert len(opening) == 6 and ((ems[opening] > 0).sum() > 100).all()
