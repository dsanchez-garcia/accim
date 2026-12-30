"""Golden master of the output IDFs of accim: 41 configurations of AddAccis, add_accis_to_idf, modify_accis,
gen_outputs_df and the aPMV setpoints, compared object by object (in their order) with the outputs of accim 1.1.0
(those of what came later, as comfort standard 24, ``b23`` and ``b24``, with the outputs of the day when it did).

Each configuration runs in its own Python process (``golden_master/runner.py write``), because eppy reads all the
models of a process with the IDD of the first one, and the configurations use EnergyPlus 25.1 and 26.2. The
configurations, and how to compare with another version of accim (0.8.2, for instance), are in
golden_master/README.md. After an intended change of the output IDFs, write the golden files again with
``python -m pytest tests/core/test_golden_master.py -q -p no:cacheprovider --update-golden`` and check the change.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from accim.energyplus import find_energyplus

from ._golden import check_golden, text_diff
from .golden_master import configs, runner

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
GOLDEN = HERE / 'golden_master' / 'golden'
TEST_NAME = 'test_the_outputs_are_those_of_the_golden_master'


def _missing_versions(name):
    return [v for v in configs.energyplus_versions(name) if find_energyplus(v, required=False) is None]


@pytest.fixture(scope='session')
def golden_master_outputs(request, tmp_path_factory):
    """Run the selected configurations (each in its own process, several at a time); return the folder and log."""
    selected = [item.callspec.params['name'] for item in request.session.items
                if getattr(item, 'originalname', None) == TEST_NAME and hasattr(item, 'callspec')]
    names = [name for name in selected if not _missing_versions(name)]
    out = tmp_path_factory.mktemp('golden_master')
    if not names:
        return out, ''
    # The accim of this working tree, whatever is installed
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, [str(REPO), os.environ.get('PYTHONPATH')])))
    jobs = str(min(4, os.cpu_count() or 1))
    result = subprocess.run([sys.executable, str(HERE / 'golden_master' / 'runner.py'), 'write', str(out),
                             '--jobs', jobs, '--only', *names], env=env, capture_output=True, text=True)
    return out, result.stdout + result.stderr


@pytest.mark.parametrize('name', configs.NAMES)
def test_the_outputs_are_those_of_the_golden_master(name, golden_master_outputs, update_golden):
    missing = _missing_versions(name)
    if missing:
        pytest.skip(f'needs EnergyPlus {", ".join(missing)}')
    out, log = golden_master_outputs
    actual = out / f'{name}.txt'
    if not actual.exists():
        pytest.fail(f'The configuration {name} failed:\n{log}', pytrace=False)

    check_golden(GOLDEN / f'{name}.txt.xz', actual.read_bytes(), update_golden,
                 what=f'The output of the configuration {name}', dump=actual)


def test_every_configuration_has_a_golden_file_and_every_golden_file_a_configuration():
    assert sorted(p.name[:-len('.txt.xz')] for p in GOLDEN.glob('*.txt.xz')) == sorted(configs.NAMES)


def test_the_configurations_that_accim_0_x_cannot_run_are_not_run_with_it():
    # accim 0.x has no comfort standard 24 (b23 and b24, 2026-12-10) nor ventilation control 4 (b30 and b31,
    # 2026-12-28, and s12, 2026-12-29), so runner.py write --legacy skips them
    def new(name):
        kwargs = configs.BATCH.get(name, {}).get('kwargs', {})
        calls = [kwargs for _, kwargs in configs.SINGLE.get(name, {}).get('calls', [])]
        return (24 in kwargs.get('comfort_standard', []) or 4 in kwargs.get('ventilation_control', [])
                or any(call.get('ventilation_control') == 4 for call in calls))

    assert configs.NOT_IN_LEGACY == ('b23_vrf_ac_sun2026', 'b24_vrf_mm_sun2026_arguments', 'b30_vrf_mm_auto_opening',
                                     'b31_ex_mm_ptac_auto_opening', 's12_apmv_auto_opening')
    assert [name for name in configs.NAMES if new(name)] == list(configs.NOT_IN_LEGACY)
    assert runner.names_to_write(None, legacy=False) == configs.NAMES
    assert runner.names_to_write(None, legacy=True) == [name for name in configs.NAMES
                                                        if name not in configs.NOT_IN_LEGACY]
    assert runner.names_to_write(['b24_vrf_mm_sun2026_arguments', 'b01_vrf_ac_all'], legacy=True) == ['b01_vrf_ac_all']
    assert runner.names_to_write(['b24_vrf_mm_sun2026_arguments'], legacy=False) == ['b24_vrf_mm_sun2026_arguments']


def test_the_arguments_that_accim_0_x_does_not_have_are_left_out():
    # The mixed mode of the setpoints of the aPMV (s10 and s11): with accim 0.x, those setpoints without it
    for name, frequencies in (('s10_apmv_mixed_mode', ['hourly']),
                              ('s11_apmv_mixed_mode_scheduled_vent', ['hourly', 'timestep'])):
        [_, (call, kwargs)] = configs.SINGLE[name]['calls']
        assert call == 'apmv' and kwargs['mixed_mode'] and kwargs['ventilation_control'] == 2
        assert runner._arguments(kwargs, True, True) == {'outputs_freq': frequencies, 'verbose_mode': False}
        assert runner._arguments(kwargs, False, True) == kwargs
    # The ventilation control of AddAccis is in accim 0.x
    assert runner._arguments({'ventilation_control': [1], 'mixed_mode_control': 'rule'}, True) == {'VentCtrl': [1]}


def test_the_canonical_text_keeps_the_objects_and_their_order_but_not_the_comments_or_the_spaces():
    text = ('Version,25.1;  ! a comment\r\n'
            'Schedule:Compact,\n    On,   !- Name\n    Any Number,\n    Through: 12/31,\n'
            '    For: AllDays,\n    Until: 24:00,1;\n\nOutput:VariableDictionary,IDF;\n')

    assert runner.canonical_idf(text) == ('Version,\n    25.1;\n\n'
                                          'Schedule:Compact,\n    On,\n    Any Number,\n    Through: 12/31,\n'
                                          '    For: AllDays,\n    Until: 24:00,\n    1;\n\n'
                                          'Output:VariableDictionary,\n    IDF;\n')
    swapped = runner.canonical_idf('Output:VariableDictionary,IDF;\nVersion,25.1;')
    in_order = runner.canonical_idf('Version,25.1;\nOutput:VariableDictionary,IDF;')
    assert swapped != in_order
    assert runner.compare_file(swapped, in_order, ignore_order=False) is not None
    assert runner.compare_file(swapped, in_order, ignore_order=True) is None


def test_the_outputs_of_a_configuration_can_be_split_by_file():
    text = runner.canonical_outputs({'b.idf': b'Version,25.1;', 'df_outputs.csv': b'a,b\r\n1,2\r\n'}).decode()

    assert runner.split_outputs(text) == {'b.idf': 'Version,\n    25.1;', 'df_outputs.csv': 'a,b\n1,2'}
    assert runner.split_outputs(runner.canonical_outputs({}).decode()) == {'(no output files)': ''}


def test_the_diff_of_a_different_output_starts_at_its_first_difference():
    # Long texts with changes all along them from line 150001 (as a configuration with many output IDFs whose programs
    # change, b01, whose complete diff took difflib more than 25 minutes)
    expected = '\n'.join(f'line {i}' for i in range(200000)).encode()
    actual = '\n'.join(f'changed {i}' if i >= 150000 and i % 100 == 0 else f'line {i}' for i in range(200000)).encode()

    diff = text_diff(expected, actual, max_lines=12).splitlines()

    assert diff[:5] == ['--- golden', '+++ actual', '@@ -149999,5 +149999,5 @@', ' line 149998', ' line 149999']
    assert diff[5:7] == ['-line 150000', '+changed 150000']
    assert len(diff) == 13 and diff[-1] == '... (more lines)'
