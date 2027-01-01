"""Tests for accim.sim.generation: the combinations of arguments of AddAccis and its output IDFs.

AddAccis writes one output IDF for each combination of comfort standard, category, comfort mode, HVAC mode,
ventilation control... Only the programs SetInputData_<zone> change between them: set_combination sets them in the
model, which eppy then saves as each output IDF.
"""
import os
import re
import shutil
import subprocess
import sys
import warnings
from pathlib import Path

import pytest

from accim.energyplus import idd_path
from accim.sim.generation import (
    Combination,
    GenerationArguments,
    OutputIdfs,
    check_combinations,
    combinations,
    output_name,
    set_combination,
    valid_values,
)

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
IDD_25_1 = Path(idd_path('25.1'))


def _air_conditioned(**kwargs):
    return GenerationArguments.air_conditioned(**kwargs)


def _key(c):
    return c.comfort_standard, c.category, c.comfort_mode, c.hvac_mode, c.ventilation_control


def test_only_the_categories_of_each_comfort_standard_give_output_idfs():
    args = _air_conditioned(comfort_standard=[1, 2], category=[1, 80], comfort_mode=[3])

    assert [_key(c) for c in combinations(args)] == [(1, 1, 3, 0, None), (2, 80, 3, 0, None)]


def test_the_categories_and_comfort_modes_of_a_comfort_standard():
    # INT ASHRAE55 (2): the acceptability of 80 and 90 %; INT EN16798 (1): the categories 1 to 3
    assert valid_values(2) == ([80, 90], [0, 1, 2, 3])
    assert valid_values(1)[0] == [1, 2, 3]
    # CHN GBT50785 Cold (4) only has setpoints for the comfort mode 3
    assert valid_values(4) == ([1, 2], [3])


def test_arguments_that_give_no_output_idf_are_an_error():
    # The categories of INT ASHRAE55 are 80 and 90: before, AddAccis said that the number of output IDFs was going
    # to be 0, and ended
    args = _air_conditioned(comfort_standard=[2], category=[1], comfort_mode=[3])
    combos = list(combinations(args))
    assert combos == []

    with pytest.raises(ValueError, match=r'No output IDF can be generated with comfort_standard=\[2\]: comfort '
                                         r'standard 2 = INT ASHRAE55 has the categories \[80, 90\] and the comfort '
                                         r'modes \[0, 1, 2, 3\], and category=\[1\] and comfort_mode=\[3\]\.'):
        check_combinations(args, combos)


@pytest.mark.parametrize('arguments, reason', [
    # A number that is not that of a comfort standard was left out without a word
    (dict(comfort_standard=[999]), r'\[999\] is not the number of a comfort standard'),
    (dict(comfort_standard=[]), r'comfort_standard is an empty list'),
    # The cause is not the category, which is valid
    (dict(setpoint_tolerance_start=0.5, setpoint_tolerance_end=0.1),
     r'setpoint_tolerance_start=0.5, setpoint_tolerance_end=0.1 and setpoint_tolerance_step=0.1 give no tolerance'),
    (dict(hvac_mode=[1], ventilation_control=[2, 3]),
     r'hvac_mode=\[1\] has natural ventilation only \(HVAC mode 1\), whose ventilation controls are 0 and 1, and '
     r'ventilation_control=\[2, 3\]'),
    (dict(hvac_mode=[1], ventilation_control=[4]),
     r'hvac_mode=\[1\] has natural ventilation only \(HVAC mode 1\), whose ventilation controls are 0 and 1, and '
     r'ventilation_control=\[4\]'),
    (dict(hvac_mode=[2], ventilation_control=[0], max_wind_speed=[]), r'max_wind_speed is an empty list'),
])
def test_the_error_says_why_no_output_idf_can_be_generated(arguments, reason):
    values = dict(comfort_standard=[1], category=[1], comfort_mode=[3])
    values.update(arguments)
    mixed_mode = 'hvac_mode' in values
    args = GenerationArguments(**values) if mixed_mode else GenerationArguments.air_conditioned(**values)
    combos = list(combinations(args))
    assert combos == []

    with pytest.raises(ValueError, match=r'No output IDF can be generated with comfort_standard=.*: ' + reason) as error:
        check_combinations(args, combos)
    # And not the categories of a comfort standard that has them
    assert ('has the categories' in str(error.value)) is False


def test_comfort_mode_2_of_comfort_standard_24_without_its_offset_is_told_by_the_combinations():
    args = _air_conditioned(comfort_standard=[24], category=[80], comfort_mode=[2])
    with pytest.warns(UserWarning, match='need set_offset'):
        combos = list(combinations(args))
    assert combos == []

    with warnings.catch_warnings():
        warnings.simplefilter('error')
        check_combinations(args, combos)


def test_a_comfort_standard_without_output_idfs_among_others_is_a_warning():
    args = _air_conditioned(comfort_standard=[1, 2], category=[1], comfort_mode=[3])
    combos = list(combinations(args))
    assert [_key(c) for c in combos] == [(1, 1, 3, 0, None)]

    with pytest.warns(UserWarning, match=r'No output IDF is generated for some of comfort_standard=\[1, 2\]: '
                                         r'comfort standard 2 = INT ASHRAE55 has the categories \[80, 90\] and the '
                                         r'comfort modes \[0, 1, 2, 3\], and category=\[1\] and '
                                         r'comfort_mode=\[3\]\.'):
        check_combinations(args, combos)
    # A number that is not that of a comfort standard, among others that are
    args = _air_conditioned(comfort_standard=[1, 999], category=[1], comfort_mode=[3])
    with pytest.warns(UserWarning, match=r'\[999\] is not the number of a comfort standard'):
        check_combinations(args, list(combinations(args)))
    # Nothing to tell when every comfort standard gives output IDFs, nor with the setpoints based on the PMV
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        args = _air_conditioned(comfort_standard=[1, 2], category=[1, 80], comfort_mode=[3])
        check_combinations(args, list(combinations(args)))
        check_combinations(args, list(combinations(args, setpoint_type='pmv')), setpoint_type='pmv')
        args = _air_conditioned(comfort_standard=[0], category=[1], comfort_mode=[3])
        check_combinations(args, list(combinations(args)))


def _warnings_of(**arguments):
    """The warnings of the combinations of some arguments, in mixed mode if they have an HVAC mode."""
    values = dict(dict(comfort_standard=[1], category=[1], comfort_mode=[3]), **arguments)
    args = GenerationArguments(**values) if 'hvac_mode' in values else _air_conditioned(**values)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        check_combinations(args, list(combinations(args)))
    return [str(warning.message) for warning in caught]


@pytest.mark.parametrize('arguments, message', [
    # The category 0, that of the first one of a list that begins with 0
    (dict(category=[0, 1]), 'category=[0]: comfort standard 1 = INT EN16798 has the categories [1, 2, 3].'),
    (dict(comfort_standard=[0, 1, 2], category=[2, 80, 85]),
     'category=[85]: comfort standard 1 = INT EN16798 has the categories [1, 2, 3]; comfort standard 2 = INT ASHRAE55 '
     'has the categories [80, 90].'),
    (dict(comfort_mode=[0.1, 3]),
     'comfort_mode=[0.1]: comfort standard 1 = INT EN16798 has the comfort modes [0, 1, 2, 3].'),
    (dict(comfort_standard=[23], category=[80], comfort_mode=[1, 4, 5]),
     'comfort_mode=[4, 5]: comfort standard 23 = JPN Aqilah2025 has the comfort modes [0, 1, 2, 3].'),
    (dict(hvac_mode=[0, 1], ventilation_control=[0, 2, 4]),
     'ventilation_control=[2, 4]: natural ventilation (HVAC mode 1) has the ventilation controls 0 and 1.'),
])
def test_the_values_of_a_list_that_no_comfort_standard_of_the_call_has_are_told(arguments, message):
    # Until 2027-01-01 they were left out without a word
    assert _warnings_of(**arguments) == [f'No output IDF is generated with {message}']


@pytest.mark.parametrize('arguments', [
    # Calls of the README, the guide and the notebook of AddAccis: each comfort standard takes its own values of the
    # lists, and a message for those that it does not have would be in almost every call with several of them
    dict(comfort_standard=[1, 2], category=[1, 2, 3, 80, 90], comfort_mode=[0, 3]),
    dict(comfort_standard=[0, 1, 2, 3], category=[1, 2, 3, 80, 90], comfort_mode=[0, 1, 2, 3], hvac_mode=[0, 1, 2],
         ventilation_control=[0, 1, 2, 3]),
    dict(comfort_standard=[1, 14], category=[1, 2, 3, 80, 90],
         comfort_mode=[0, 0.1, 0.2, 0.3, 0.4, 0.5, 1, 1.1, 1.2, 1.3, 1.4, 1.5, 2, 3]),
    dict(comfort_standard=[1, 24], category=[1, 80], comfort_mode=[1]),
    # ESP CTE has no categories nor comfort modes, and full air-conditioning no ventilation
    dict(comfort_standard=[0], category=[0, 1], comfort_mode=[3, 7]),
    dict(hvac_mode=[0], ventilation_control=[0, 2]),
])
def test_the_values_that_only_some_comfort_standards_have_are_not_told(arguments):
    assert _warnings_of(**arguments) == []


def test_what_is_left_out_is_told_once():
    # No category of the list is of comfort standard 1, which has no output IDF
    messages = _warnings_of(comfort_standard=[0, 1], category=[80, 90])
    assert len(messages) == 1 and messages[0].startswith('No output IDF is generated for some of comfort_standard=')
    # The comfort modes that have no setpoints are told by combinations
    messages = _warnings_of(comfort_standard=[4], comfort_mode=[0, 3])
    assert len(messages) == 1 and '(4, 0)' in messages[0]
    # Natural ventilation without any of its ventilation controls
    messages = _warnings_of(hvac_mode=[0, 1], ventilation_control=[2])
    assert len(messages) == 1 and messages[0].startswith('No output IDF is generated for some of hvac_mode=[0, 1]')


def test_comfort_standard_0_has_no_category_or_comfort_mode():
    args = _air_conditioned(comfort_standard=[0], category=[1, 2], comfort_mode=[0, 3])

    combos = list(combinations(args))

    assert [_key(c) for c in combos] == [(0, None, None, 0, None)]
    assert output_name('model', combos[0]) == 'model[CS_ESP CTE[CA_X[CM_X[HM_0[VC_X[VO_X[MT_X[MW_X[AT_0.1[NS_X.idf'


def test_combinations_without_setpoints_are_skipped_with_a_warning():
    # CHN GBT50785 Cold (4) only has setpoints for the comfort mode 3
    args = _air_conditioned(comfort_standard=[4], category=[1], comfort_mode=[0, 3])

    with pytest.warns(UserWarning, match=r'\(4, 0\)'):
        combos = list(combinations(args))

    assert [_key(c) for c in combos] == [(4, 1, 3, 0, None)]


def test_natural_ventilation_has_only_the_ventilation_controls_0_and_1():
    args = GenerationArguments(comfort_standard=[1], category=[3], comfort_mode=[3], hvac_mode=[0, 1, 2],
                               ventilation_control=[0, 2, 4])

    with warnings.catch_warnings():
        warnings.simplefilter('error')
        keys = [_key(c) for c in combinations(args)]

    assert keys == [(1, 3, 3, 0, None), (1, 3, 3, 1, 0), (1, 3, 3, 2, 0), (1, 3, 3, 2, 2), (1, 3, 3, 2, 4)]


def test_the_ventilation_controls_that_do_not_exist_and_that_a_mode_does_not_have():
    def check(**arguments):
        args = GenerationArguments(**dict(dict(comfort_standard=[1], category=[3], comfort_mode=[3], hvac_mode=[2]),
                                          **arguments))
        combos = list(combinations(args))
        check_combinations(args, combos)
        return [combination.ventilation_control for combination in combos]

    assert check(ventilation_control=[0, 1, 2, 3, 4]) == [0, 1, 2, 3, 4]
    # Until 2026-12-28 an output IDF with a number that is not a ventilation control was written: its EMS programs left
    # the ventilation setpoint without a value, and EnergyPlus stopped
    for given in ([5], [0, 5]):
        with pytest.raises(ValueError, match=r'ventilation_control \[5\] is not valid \(valid: \[0, 1, 2, 3, 4\]\)'):
            check(ventilation_control=given)
    # They are not used in full air-conditioning, nor with the setpoints based on the PMV
    assert check(hvac_mode=[0], ventilation_control=[5]) == [None]
    # The automatic opening (4) is of mixed mode, with both ways of deciding when the windows open
    assert check(ventilation_control=[4], mixed_mode_control='rule') == check(ventilation_control=[4]) == [4]
    assert check(hvac_mode=[0, 1], ventilation_control=[0, 4], mixed_mode_control='rule') == [None, 0]


def test_the_hvac_modes_that_do_not_exist():
    def check(*modes):
        args = GenerationArguments(comfort_standard=[1], category=[3], comfort_mode=[3], hvac_mode=list(modes))
        combos = list(combinations(args))
        check_combinations(args, combos)
        return [(combination.hvac_mode, combination.ventilation_control) for combination in combos]

    # Until 2026-12-31 an output IDF with another number was written: its EMS programs left the thermostats with the
    # values of their schedules, 20 and 24 °C at all times, and EnergyPlus simulated it without a message
    for given, unknown in (([3], '3'), ([0, 3], '3'), ([-1], '-1'), ([2.5], '2.5'), (['x'], "'x'"), ([None], 'None')):
        with pytest.raises(ValueError, match=re.escape(f'hvac_mode [{unknown}] is not valid (valid: [0, 1, 2])')):
            check(*given)
    # The text of a number is that number, also for the default of the ventilation control
    assert check('0', '1', '2') == check(0, 1, 2) == [(0, None), (1, 0), (2, 4)]


def test_tolerances_and_ventilation_lists_multiply_the_output_idfs():
    args = GenerationArguments(comfort_standard=[1], category=[3], comfort_mode=[3], hvac_mode=[2], ventilation_control=[0],
                               ventilation_setpoint_offset=[0, 1], setpoint_tolerance_start=0.1, setpoint_tolerance_end=0.3, setpoint_tolerance_step=0.1)

    names = [output_name('m', c) for c in combinations(args)]

    assert names == [
        'm[CS_INT EN16798[CA_3[CM_3[HM_2[VC_0[VO_0.0[MT_50.0[MW_50.0[AT_0.1[NS_X.idf',
        'm[CS_INT EN16798[CA_3[CM_3[HM_2[VC_0[VO_0.0[MT_50.0[MW_50.0[AT_0.2[NS_X.idf',
        'm[CS_INT EN16798[CA_3[CM_3[HM_2[VC_0[VO_0.0[MT_50.0[MW_50.0[AT_0.3[NS_X.idf',
        'm[CS_INT EN16798[CA_3[CM_3[HM_2[VC_0[VO_1.0[MT_50.0[MW_50.0[AT_0.1[NS_X.idf',
        'm[CS_INT EN16798[CA_3[CM_3[HM_2[VC_0[VO_1.0[MT_50.0[MW_50.0[AT_0.2[NS_X.idf',
        'm[CS_INT EN16798[CA_3[CM_3[HM_2[VC_0[VO_1.0[MT_50.0[MW_50.0[AT_0.3[NS_X.idf',
    ]


@pytest.mark.parametrize('start, end, step, expected', [
    (0.1, 0.1, 0.1, [0.1]),
    (0, 1, 0.25, [0, 0.25, 0.5, 0.75, 1]),
    # numpy.arange(0.1, 0.3 + 0.1, 0.1) gives 0.4 too, as accim 0.x did
    (0.1, 0.3, 0.1, [0.1, 0.2, 0.3]),
    (0.05, 0.05, 0.15, [0.05]),
])
def test_tolerances_include_the_last_one_and_no_more(start, end, step, expected):
    args = GenerationArguments(comfort_standard=[1], category=[3], comfort_mode=[3], setpoint_tolerance_start=start, setpoint_tolerance_end=end,
                               setpoint_tolerance_step=step)

    assert args.tolerances() == pytest.approx(expected)


def test_tolerance_steps_must_be_positive():
    args = GenerationArguments(comfort_standard=[1], category=[3], comfort_mode=[3], setpoint_tolerance_step=0)

    with pytest.raises(ValueError, match='setpoint_tolerance_step must be greater than 0'):
        args.tolerances()


def test_pmv_control_has_one_output_idf_and_the_name_suffix():
    args = _air_conditioned(comfort_standard=[1, 2], category=[3], comfort_mode=[3], name_suffix='office')

    combos = list(combinations(args, setpoint_type='pmv'))

    assert len(combos) == 1 and combos[0].is_pmv
    assert output_name('m', combos[0], args.name_suffix) == 'm[CS_PMV[CA_X[CM_X[HM_0[VC_X[VO_X[MT_X[MW_X[AT_X[NS_office.idf'


def test_generation_arguments_are_normalised():
    args = GenerationArguments(comfort_standard=1, category=3, comfort_mode=3, ventilation_setpoint_offset=1, cooling_season_start='01/05',
                               cooling_season_end=274, name_suffix=None)

    assert (args.comfort_standard, args.category, args.comfort_mode, args.ventilation_setpoint_offset) == ([1], [3], [3], [1.0])
    assert (args.cooling_season_start, args.cooling_season_end, args.name_suffix) == (121, 274, '')
    with pytest.raises(ValueError, match='cooling_season_end'):
        GenerationArguments(comfort_standard=[1], category=[3], comfort_mode=[3], cooling_season_end='31/02')


class _CountingIDF:
    """An IDF class that counts the files it reads."""
    read = []

    def __init__(self, path):
        _CountingIDF.read.append(path)
        self.path = path


def test_output_idfs_are_read_when_they_are_used(monkeypatch):
    monkeypatch.setattr(_CountingIDF, 'read', [])
    idfs = OutputIdfs({'a.idf': '/x/a.idf', 'b.idf': '/x/b.idf'}, _CountingIDF)

    assert (len(idfs), list(idfs), idfs.paths['b.idf']) == (2, ['a.idf', 'b.idf'], '/x/b.idf')
    assert _CountingIDF.read == []
    assert idfs['a.idf'].path == '/x/a.idf'
    assert idfs['a.idf'] is idfs['a.idf']
    assert _CountingIDF.read == ['/x/a.idf']


@pytest.mark.skipif(not (IDD_25_1.exists() and SAMPLE_IDF.exists()),
                    reason='needs EnergyPlus 25.1 and the sample IDF of the repository')
def test_set_combination_sets_the_arguments_of_each_zone(tmp_path):
    from accim.sim.accis import add_accis_to_idf, load_idf
    from accim.sim.ems.inputs import input_programs, read_inputs

    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    idf = load_idf(tmp_path / 'model.idf', 'auto')
    add_accis_to_idf(idf, script_type='vrf_mm', supply_air_temp_input_method='temperature difference',
                     output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                     setpoint_type='temperature', verbose=False)
    args = GenerationArguments(comfort_standard=[1, 99], category=[3], comfort_mode=[3], hvac_mode=[0, 2], ventilation_control=[0],
                               custom_slope=0.31, custom_intercept=17.8, min_outdoor_temp_offset=[3])
    combos = list(combinations(args))
    assert [(c.comfort_standard, c.hvac_mode) for c in combos] == [(1, 0), (1, 2), (99, 0), (99, 2)]

    for combination in combos:
        set_combination(idf, args, combination)
        for program in input_programs(idf).values():
            values = read_inputs(program)
            assert (values['ComfStand'], values['HVACmode'], values['m'], values['MultiplierVOF']) == (
                combination.comfort_standard, combination.hvac_mode, 0.31, 0.25)
            # With HVACmode 0, the ventilation arguments are those of no ventilation
            assert values['MinOToffset'] == (7 if combination.hvac_mode == 0 else 3)

    programs = {p.Name: p for p in idf.idfobjects['EnergyManagementSystem:Program']}
    for zone in ['Block1_Zone1', 'Block1_Zone2']:
        lines = list(programs[f'SetInputData_{zone}'].fieldvalues[2:])
        assert lines[0] == 'set ComfStand = 99'
        assert {'set m = 0.31', 'set CATcoolOffset = 0', 'set MultiplierVOF = 0.25'} <= set(lines)
    assert list(programs['SetAST'].fieldvalues[2:]) == ['run SetAST_Master']


@pytest.mark.skipif(not (IDD_25_1.exists() and SAMPLE_IDF.exists()),
                    reason='needs EnergyPlus 25.1 and the sample IDF of the repository')
def test_the_model_does_not_depend_on_the_hash_seed(tmp_path):
    # accim 0.x took the zones from a set, so their order, and that of the objects of each zone, changed from one
    # Python process to another (the hashes of strings)
    shutil.copy(SAMPLE_IDF, tmp_path / 'model.idf')
    script = (
        'import sys\n'
        'from accim.sim.accis import add_accis_to_idf, load_idf\n'
        'idf = load_idf(sys.argv[1], "auto")\n'
        'add_accis_to_idf(idf, script_type="vrf_mm", supply_air_temp_input_method="temperature difference",\n'
        '                 output_type="standard", output_frequencies=["hourly"], keep_existing_outputs=False,\n'
        '                 setpoint_type="temperature", verbose=False)\n'
        'idf.saveas(sys.argv[2])\n'
    )
    for seed in ('1', '2'):
        subprocess.run([sys.executable, '-c', script, str(tmp_path / 'model.idf'), str(tmp_path / f'seed_{seed}.idf')],
                       check=True, cwd=REPO, env=dict(os.environ, PYTHONHASHSEED=seed), timeout=600)

    assert (tmp_path / 'seed_1.idf').read_bytes() == (tmp_path / 'seed_2.idf').read_bytes()


def test_combination_is_hashable_and_comparable():
    a = Combination(1, 3, 3, 0, None, None, None, None, 0.1)

    assert a == Combination(1, 3, 3, 0, None, None, None, None, 0.1)
    assert len({a, Combination(1, 3, 3, 0, None, None, None, None, 0.1)}) == 1
    assert not a.is_pmv
