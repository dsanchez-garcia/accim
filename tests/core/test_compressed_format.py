"""The models with the ACCIS saved in the compressed format of eppy (``idf.outputtype = 'compressed'``), which writes
the whole model in one line, much faster than its standard format.

In that line, a field that begins with '!' comments out the rest of the model. The programs SetAST_Master,
SetAST_CS<n>_<chunk> and WarnMissingHook had lines of comments until 2026-12-31, so EnergyPlus stopped with the models
saved so ("[EnergyManagementSystem:Program][SetAST_Master] - Missing required property 'lines'"), and the programs of
the hooks of the backend of the API were not found in the text of their files, with which run_ep refuses the models that
need a hook.
"""
import shutil
import subprocess
from types import SimpleNamespace

import pandas as pd
import pytest

from accim.sim.ems import hook_setpoints as hs
from accim.sim.ems.programs import accis_programs
from accim.sim.ems.set_feedback import feedback_zones_of_file
from accim.sim.ems.setast import HOOK_COMFORT_MODES, MODULAR_COMFORT_MODES, master_program_lines, subprograms

from .test_comfort_hooks import EPW, IDD_25_1, ZONES, _model, needs_energyplus, needs_idd

MESSAGE = 'Output:PreprocessorMessage'


def _field(value):
    """A field as text, the numbers whatever their digits are (1 and 1.0)."""
    try:
        return str(float(value))
    except ValueError:
        return str(value).strip()


def _objects(idf):
    """The objects of a model with their fields, without the empty ones at the end, by type. Some schedules of accim
    have two fields in one ('Until: 24:00,4'), which are two in the file."""
    found = {}
    for name, objects in idf.idfobjects.items():
        for obj in objects:
            fields = [_field(field) for value in obj.fieldvalues[1:] for field in str(value).split(',')]
            while fields and not fields[-1]:
                fields.pop()
            found.setdefault(name.upper(), []).append(fields)
    return found


def _saved(idf, path, output_type='compressed'):
    before = idf.outputtype
    idf.outputtype = output_type
    idf.saveas(str(path))
    idf.outputtype = before
    return path


def test_the_programs_have_no_comments():
    every_standard = [*MODULAR_COMFORT_MODES, *HOOK_COMFORT_MODES]
    programs = {'SetAST_Master': master_program_lines(every_standard), **subprograms(every_standard),
                **subprograms(every_standard, outdoor_metric=True),
                hs.MISSING_HOOK_PROGRAM: hs.missing_hook_program_lines('Zone1')}
    for mixed_mode in (False, True):
        model = SimpleNamespace(ems_names=['Zone1'], ems_zones=['Zone1'], is_mixed_mode=mixed_mode,
                                windows=['Window1'] * mixed_mode, window_zones=['Zone1'] * mixed_mode,
                                script_type='vrf_mm' if mixed_mode else 'vrf_ac')
        programs.update(accis_programs(model))

    assert {name: [line for line in lines if '!' in line] for name, lines in programs.items()} == dict.fromkeys(
        programs, [])
    assert len(programs) > 60


@needs_idd
@pytest.mark.parametrize('script_type', ['vrf_ac', 'vrf_mm'])
def test_a_model_in_the_compressed_format_is_read_again_with_the_same_objects(tmp_path, script_type):
    from accim.sim.accis import load_idf
    from accim.sim.comfort_hooks import apply_athb_setpoints

    idf = _model(tmp_path, script_type=script_type)
    # With the programs of a hook too, and those of its warning
    apply_athb_setpoints(idf)
    path = _saved(idf, tmp_path / 'compressed.idf')

    # One line of eppy with the line endings, and the model
    assert len(path.read_text(encoding='latin-1').strip().splitlines()) == 2
    assert _objects(load_idf(path)) == _objects(idf)


@needs_idd
def test_the_programs_of_the_hooks_are_found_in_a_file_of_one_line(tmp_path, monkeypatch):
    from accim.run import run_ep
    from accim.sim.comfort_hooks import apply_athb_setpoints, apply_sun2026_setpoints
    from accim.sim.ems.hook_arguments import hook_arguments, hook_arguments_of_file

    idf = _model(tmp_path)
    plain = _saved(idf, tmp_path / 'plain.idf')
    apply_athb_setpoints(idf)
    hooked = _saved(idf, tmp_path / 'hooked.idf')
    (tmp_path / 'fallback').mkdir()
    with_fallback = _model(tmp_path / 'fallback')
    apply_sun2026_setpoints(with_fallback, comfort_mode=1, ems_fallback=True)
    fallback = _saved(with_fallback, tmp_path / 'fallback.idf')

    assert [sorted(hs.hook_zones_of_file(path)) for path in (plain, hooked, fallback)] == [[], ZONES, ZONES]
    assert [sorted(feedback_zones_of_file(path)) for path in (plain, hooked, fallback)] == [[], [], ZONES]
    assert hook_arguments_of_file(hooked) == hook_arguments(idf) is not None
    # As with the other formats, run_ep does not simulate a model without the hook that it needs
    shutil.copy(EPW, tmp_path / 'Seville.epw')
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match=r'which the EMS backend cannot run: hooked\.idf\. '):
        run_ep(only_accim_idfs=False, confirm=True, energyplus_version='auto')


@needs_idd
def test_the_models_that_need_a_hook_say_it(tmp_path):
    from accim.sim.comfort_hooks import apply_athb_setpoints

    idf = _model(tmp_path)
    assert not idf.idfobjects[MESSAGE]
    # An own message of the model stays
    idf.newidfobject(MESSAGE, Preprocessor_Name='Mine', Error_Severity='Information', Message_Line_1='Hello')
    apply_athb_setpoints(idf)
    hs.set_missing_hook_code(idf)
    [own, message] = _objects(idf)[MESSAGE.upper()]
    assert own == ['Mine', 'Information', 'Hello'] and message == ['accim', 'Information', *hs.MISSING_HOOK_MESSAGE]
    assert not [line for line in message if set(line) & set(',;!') or len(line) > 100]
    # Without the programs of the hook, the model does not have it
    for program in list(idf.idfobjects['EnergyManagementSystem:Program']):
        if program.Name.startswith(hs.PROGRAM_PREFIX):
            idf.removeidfobject(program)
    hs.set_missing_hook_code(idf)
    assert _objects(idf)[MESSAGE.upper()] == [own]


@needs_energyplus
def test_energyplus_gives_the_same_results_with_the_compressed_format(tmp_path):
    from accim.sim.comfort_hooks import apply_athb_setpoints

    idf = _model(tmp_path)
    period = idf.idfobjects['RunPeriod'][0]
    period.Begin_Month, period.Begin_Day_of_Month, period.End_Month, period.End_Day_of_Month = 7, 1, 7, 1
    apply_athb_setpoints(idf)
    results = {}
    for output_type in ('standard', 'compressed'):
        path = _saved(idf, tmp_path / f'{output_type}.idf', output_type)
        folder = tmp_path / output_type
        done = subprocess.run([str(IDD_25_1.parent / 'energyplus.exe'), '-d', str(folder), '-r', '-w', str(EPW),
                               str(path)], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        errors = (folder / 'eplusout.err').read_text(errors='replace')
        assert done.returncode == 0, errors[-3000:]
        # The message of the model, in every simulation; and the severe error, without the hook only
        assert all(line in errors for line in hs.MISSING_HOOK_MESSAGE)
        assert f'error code = {hs.MISSING_HOOK_CODE}.00' in errors
        results[output_type] = pd.read_csv(folder / 'eplusout.csv')

    assert len(results['standard']) == 24
    # The standard format has 7 digits of each number, and the compressed one all of them
    pd.testing.assert_frame_equal(results['standard'], results['compressed'], check_exact=False, rtol=1e-6, atol=1e-6)
