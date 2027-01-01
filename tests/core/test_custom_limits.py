"""The limits of the outdoor temperature of the custom model (comfort standard 99). A setpoint follows the outdoor
temperature from its lower limit to its upper one, so with the lower one above the upper one it is constant: since
2026-12-31, AddAccis, modify_accis, the prompts and the forms of the graphical interface do not take it.
tests/parametric_and_optimisation/test_pairs_of_values.py has the limits of the studies."""
import copy
import shutil
import warnings
from pathlib import Path

import pytest

from accim.gui import forms
from accim.sim import accis, prompts
from accim.sim.arguments import (CustomRegime, check_custom_limits, check_custom_regimes, check_regime_limits,
                                 crossed_custom_limits, has_regime_always)
from accim.sim.ems.inputs import input_programs, read_inputs

from .test_gui import _form
from .test_imac_r import SAMPLE_IDF, needs_idd
from .test_prompts import _confirmed, _Script

LEGACY_IDF = next((Path(SAMPLE_IDF).parents[2] / 'jupyter_notebooks' / 'runEp').glob('TestModel_V2510*.idf'), None)
COOLING = ('custom_cooling_lower_limit', 'custom_cooling_upper_limit')
HEATING = ('custom_heating_lower_limit', 'custom_heating_upper_limit')
#: The coefficients of ASHRAE 55 with 80 % acceptability
ASHRAE = dict(custom_slope=0.31, custom_intercept=17.8, custom_cooling_offset=3.5, custom_heating_offset=-3.5,
              **dict.fromkeys(('custom_cooling_lower_limit', 'custom_heating_lower_limit'), 10),
              **dict.fromkeys(('custom_cooling_upper_limit', 'custom_heating_upper_limit'), 33.5))
SWAPPED = dict(custom_cooling_lower_limit=33.5, custom_cooling_upper_limit=10)
MESSAGE = r'custom_cooling_lower_limit \(33.5\) must not be above custom_cooling_upper_limit \(10\)'


def _regime(condition, **changes):
    return CustomRegime(**{**{name[len('custom_'):]: value for name, value in ASHRAE.items()}, **changes},
                        condition=condition)


def test_the_limits_that_cross_each_other():
    check_custom_limits(ASHRAE)
    with pytest.raises(ValueError, match=rf"^{MESSAGE} \(zone 'Z1'\): a setpoint of .* never would\. Give both\.$"):
        check_custom_limits({**ASHRAE, **SWAPPED}, 'Z1', hint='Give both.')
    crossed = crossed_custom_limits({**ASHRAE, **SWAPPED, 'custom_heating_lower_limit': 40})
    assert crossed == {'cooling': ('custom_cooling_lower_limit (33.5)', 'custom_cooling_upper_limit (10)'),
                       'heating': ('custom_heating_lower_limit (40)', 'custom_heating_upper_limit (33.5)')}
    # Equal limits, no slope, a limit that is not given and the expression of a user
    for values in (dict.fromkeys((*COOLING, *HEATING), 20), {**SWAPPED, 'custom_slope': 0},
                   {**SWAPPED, 'custom_cooling_upper_limit': None}, {**SWAPPED, 'custom_cooling_lower_limit': 'T + 2'}):
        assert crossed_custom_limits({**ASHRAE, **values}) == {}


def test_the_limits_of_the_regimes_that_cross_each_other():
    regimes = [_regime(('metric_below', 10)), _regime('always', heating_lower_limit=40)]
    # The models are read with them, and a study changes one coefficient after the other
    assert check_custom_regimes(regimes) == tuple(regimes) and has_regime_always(regimes)
    with pytest.raises(ValueError, match=r"In the regime 2 of custom_regimes \(zone 'Z1'\), heating_lower_limit \(40\) "
                                         r'must not be above heating_upper_limit \(33.5\)'):
        check_regime_limits(regimes, 'Z1')
    check_regime_limits(regimes[:1])
    assert not has_regime_always(regimes[:1]) and not has_regime_always(()) and not has_regime_always(None)


# ------------------------------------------------------------------------------------------------------------- AddAccis

def _add_accis(folder, monkeypatch, **arguments):
    """The warnings of the custom model of a call of AddAccis that does not write the output IDFs."""
    folder.mkdir()
    shutil.copy(SAMPLE_IDF, folder / 'TestModel.idf')
    monkeypatch.chdir(folder)
    values = dict(script_type='vrf_ac', supply_air_temp_input_method='temperature difference', output_type='standard',
                  output_frequencies=['hourly'], keep_existing_outputs=False, energyplus_version='auto',
                  setpoint_type='temperature', comfort_standard=[99], category=[80], comfort_mode=[3], confirm=False,
                  verbose=False)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        accis.AddAccis(**{**values, **arguments})
    return [str(warning.message) for warning in caught if 'The custom model' in str(warning.message)]


ZONE = 'Block1:Zone1'


def test_add_accis_looks_at_the_limits_before_it_reads_the_models(tmp_path, monkeypatch):
    read = []
    monkeypatch.setattr(accis, 'load_idf', lambda *args, **kwargs: read.append(args))
    cases = [({**ASHRAE, **SWAPPED}, MESSAGE),
             # Only one of them: the other is 0
             (dict(custom_slope=0.31, custom_heating_lower_limit=10),
              r'custom_heating_lower_limit \(10\) must not be above custom_heating_upper_limit \(0\): .* not given is'),
             (dict(custom_regimes=[_regime('always', cooling_lower_limit=40)]), r'In the regime 1 of custom_regimes, ')]
    for number, (values, message) in enumerate(cases):
        with pytest.raises(ValueError, match=message):
            _add_accis(tmp_path / str(number), monkeypatch, **values)
    assert not read


@needs_idd
def test_add_accis_looks_at_the_limits_of_each_zone(tmp_path, monkeypatch):
    zone = dict(comfort_standard=99, category=80, comfort_mode=3)
    with pytest.raises(ValueError, match=rf"{MESSAGE} \(zone '{ZONE}'\)"):
        _add_accis(tmp_path / 'zone', monkeypatch, zone_arguments={ZONE: SWAPPED}, **ASHRAE)
    with pytest.raises(ValueError, match=rf"{MESSAGE} \(zone '{ZONE}'\)"):
        _add_accis(tmp_path / 'other', monkeypatch, comfort_standard=[2], zone_arguments={ZONE: zone},
                   **{**ASHRAE, **SWAPPED})
    # The zones without arguments of their own have those of the call
    with pytest.raises(ValueError, match=rf'{MESSAGE}: '):
        _add_accis(tmp_path / 'call', monkeypatch, zone_arguments={ZONE: ASHRAE}, **{**ASHRAE, **SWAPPED})


@needs_idd
@pytest.mark.parametrize('arguments', [
    ASHRAE,
    {**ASHRAE, 'comfort_standard': [2], **SWAPPED},
    {**ASHRAE, 'custom_slope': 0, 'custom_intercept': 24, **SWAPPED},
    {**ASHRAE, **SWAPPED, 'custom_regimes': [_regime('always')]},
    # Every zone with its own limits, and none in the call
    {'zone_arguments': {ZONE: ASHRAE, 'Block1:Zone2': ASHRAE}},
], ids=['right', 'not used', 'no slope', 'always', 'zones'])
def test_add_accis_says_nothing_of_the_limits_that_change_nothing(tmp_path, monkeypatch, arguments):
    assert _add_accis(tmp_path / 'model', monkeypatch, **arguments) == []


@needs_idd
def test_add_accis_tells_the_custom_model_without_limits(tmp_path, monkeypatch):
    # With their defaults, 0 and 0, the setpoints were those of 0 °C, without a word
    given = {name: value for name, value in ASHRAE.items() if name not in (*COOLING, *HEATING)}
    cooling, heating = _add_accis(tmp_path / 'none', monkeypatch, **given)
    for message, names in ((cooling, COOLING), (heating, HEATING)):
        assert f'with {names[0]} and {names[1]} 0, their value if they are not given' in message
    [message] = _add_accis(tmp_path / 'one', monkeypatch, comfort_standard=[2], zone_arguments={
        ZONE: dict(comfort_standard=99, category=80, comfort_mode=3)}, **given, **dict(zip(COOLING, (10, 33.5))))
    assert f"no limits of the outdoor temperature for its heating setpoint in the zones ['{ZONE}']" in message


OFFSETS = ('custom_cooling_offset', 'custom_heating_offset')


@needs_idd
def test_add_accis_tells_the_offsets_of_the_custom_model_with_the_other_sign(tmp_path, monkeypatch):
    # With 3.5 for -3.5, the heating setpoint was the cooling one, and EnergyPlus stopped while it sized the systems
    [message] = _add_accis(tmp_path / 'sign', monkeypatch, **{**ASHRAE, 'custom_heating_offset': 3.5})
    assert 'its cooling setpoint +3.5 K and its heating setpoint +3.5 K from its comfort temperature: ' in message
    # Not given, they are 0
    without = {name: value for name, value in ASHRAE.items() if name not in OFFSETS}
    [message] = _add_accis(tmp_path / 'none', monkeypatch, **without)
    assert 'its cooling setpoint +0 K and its heating setpoint +0 K' in message and 'if they are not given' in message
    # A zone with its own
    zone = dict(comfort_standard=99, category=80, comfort_mode=3, custom_cooling_offset=-1)
    [message] = _add_accis(tmp_path / 'zone', monkeypatch, zone_arguments={ZONE: zone}, **ASHRAE)
    assert f"-1 K and its heating setpoint -3.5 K from its comfort temperature in the zones ['{ZONE}']" in message
    # The EMS adds those of the category to them
    assert not _add_accis(tmp_path / 'category', monkeypatch, category_cooling_offset=3.5,
                          category_heating_offset=-3.5, **without)


# --------------------------------------------------------------------------------------------------------- modify_accis

@pytest.fixture(scope='module')
def model(tmp_path_factory):
    """The sample model with the ACCIS and the custom model of ASHRAE 55 in its zones."""
    path = tmp_path_factory.mktemp('limits') / 'model.idf'
    shutil.copy(SAMPLE_IDF, path)
    idf = accis.load_idf(path)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        accis.add_accis_to_idf(idf, script_type='vrf_ac', supply_air_temp_input_method='temperature difference',
                               output_type='standard', output_frequencies=['hourly'], keep_existing_outputs=False,
                               setpoint_type='temperature', verbose=False)
        accis.modify_accis(idf, comfort_standard=99, category=80, comfort_mode=3, **ASHRAE)
    return idf


@pytest.fixture
def custom_model(model):
    """A copy of that model."""
    return copy.deepcopy(model)


def _limits(idf):
    return {tuple(read_inputs(program)[name] for name in ('CustAST_ACSTall', 'CustAST_ACSTaul'))
            for program in input_programs(idf).values()}


@needs_idd
def test_modify_accis_refuses_the_limits_that_cross_each_other(custom_model):
    for arguments, message in ((SWAPPED, MESSAGE), (dict(zone_arguments={ZONE: SWAPPED}), rf"{MESSAGE} \(zone 'Block1"),
                               (dict(SWAPPED, custom_slope=0.4), MESSAGE)):
        with pytest.raises(ValueError, match=message):
            accis.modify_accis(custom_model, **arguments)
        # Nothing changes then
        assert _limits(custom_model) == {(10, 33.5)}
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        accis.modify_accis(custom_model, custom_cooling_lower_limit=20, custom_cooling_upper_limit=20)
        assert _limits(custom_model) == {(20, 20)}
        # They change no setpoint without a slope
        accis.modify_accis(custom_model, custom_slope=0, custom_intercept=24, **SWAPPED)


@needs_idd
def test_modify_accis_can_give_the_limits_one_after_the_other(custom_model):
    # A script can set one argument after the other, as the first of these two limits, above the old upper one
    with pytest.warns(UserWarning, match=r"of the zones \['Block1_Zone\d', 'Block1_Zone\d'\], "
                                         r'custom_cooling_lower_limit \(40\) is above custom_cooling_upper_limit '
                                         r'\(33.5\) after this call: .* Give the other limit too\.'):
        accis.modify_accis(custom_model, custom_cooling_lower_limit=40)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        # Another argument does not say it again
        accis.modify_accis(custom_model, category_cooling_offset=0.5)
        accis.modify_accis(custom_model, custom_cooling_upper_limit=45)
    assert _limits(custom_model) == {(40, 45)}


@needs_idd
def test_modify_accis_tells_a_zone_that_gets_the_custom_model_without_limits_that_it_can_have(custom_model):
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        # The other comfort standards do not read the limits
        accis.modify_accis(custom_model, comfort_standard=2, **SWAPPED)
        accis.modify_accis(custom_model, custom_heating_lower_limit=40)
    with pytest.warns(UserWarning) as caught:
        accis.modify_accis(custom_model, zone_arguments={ZONE: dict(comfort_standard=99)})
    messages = [str(warning.message) for warning in caught if 'after this call' in str(warning.message)]
    assert len(messages) == 2 and all("of the zones ['Block1_Zone1']" in message for message in messages)
    accis.modify_accis(custom_model, comfort_standard=99, category=80, comfort_mode=3, **ASHRAE)
    with pytest.warns(UserWarning, match='has no limits of the outdoor temperature for its heating setpoint'):
        accis.modify_accis(custom_model, comfort_standard=99, **dict.fromkeys(HEATING, 0))


@needs_idd
def test_modify_accis_tells_the_offsets_of_the_custom_model_with_the_other_sign(custom_model):
    with pytest.warns(UserWarning, match=r'its cooling setpoint \+3\.5 K and its heating setpoint \+2 K from its'):
        accis.modify_accis(custom_model, comfort_standard=99, **{**ASHRAE, 'custom_heating_offset': 2})
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        accis.modify_accis(custom_model, comfort_standard=99, **ASHRAE)


@needs_idd
def test_modify_accis_looks_at_the_limits_of_the_regimes(custom_model):
    crossed = _regime('always', cooling_lower_limit=40)
    with pytest.raises(ValueError, match=r'In the regime 1 of custom_regimes, cooling_lower_limit \(40\) must not be'):
        accis.modify_accis(custom_model, custom_regimes=[crossed])
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        # The scalar limits never apply after a regime 'always'
        accis.modify_accis(custom_model, custom_regimes=[_regime('always')], **SWAPPED)
        accis.modify_accis(custom_model, custom_cooling_lower_limit=40)
    with pytest.warns(UserWarning, match=r'custom_cooling_lower_limit \(40\) is above'):
        accis.modify_accis(custom_model, custom_regimes=[], custom_cooling_lower_limit=40)


@pytest.mark.skipif(LEGACY_IDF is None, reason='needs the output IDF of accim 0.x of the repository')
def test_modify_accis_looks_at_the_limits_of_the_models_of_accim_0_x(tmp_path):
    from ._optional import read_model

    shutil.copy(LEGACY_IDF, tmp_path / 'legacy.idf')
    building = read_model(str(tmp_path / 'legacy.idf'))
    assert not input_programs(building)
    [limits] = [program for program in building.idfobjects['EnergyManagementSystem:Program']
                if program.Name == 'SetAppLimits']
    custom = dict(comfort_standard=99, category=80, comfort_mode=3)
    before = list(limits.fieldvalues)
    with pytest.raises(ValueError, match=rf'{MESSAGE}: '):
        accis.modify_accis(building, **custom, **{**ASHRAE, **SWAPPED})
    assert list(limits.fieldvalues) == before
    with warnings.catch_warnings():
        warnings.filterwarnings('error', message='In the custom model')
        # The limits of the custom model, not those of the comfort standards of the next lines of the same program
        accis.modify_accis(building, **custom, **ASHRAE)
    with pytest.warns(UserWarning, match=r'In the custom model \(comfort standard 99\), custom_cooling_lower_limit '
                                         r'\(40(\.0)?\) is above custom_cooling_upper_limit \(33.5\) after this call'):
        accis.modify_accis(building, custom_cooling_lower_limit=40)


# ----------------------------------------------------------------------------------- the prompts and the user interface

def _custom_answers(slope, cooling, heating):
    return _confirmed(
        ('Enter the Comfort Standard numbers', '99'), ('m coefficient', slope), ('n coefficient', '17.8'),
        ('offset from neutral temperature for the heating setpoint', '-3.5'),
        ('offset from neutral temperature for the cooling setpoint', '3.5'),
        *(('cooling setpoint applicability ' + text, answer) for text, answer in cooling),
        *(('heating setpoint applicability ' + text, answer) for text, answer in heating),
        ('):', '80'), ('Enter the Comfort Mode numbers', '3'), ('Enter the setpoint accuracy number', ''),
        ('CAT cooling offset modifier', ''), ('CAT heating offset modifier', ''), ('ASTtol value from', ''),
        ('ASTtol value to', ''), ('ASTtol value steps', ''))


def test_the_prompts_ask_again_for_an_upper_limit_below_the_lower_one(capsys):
    steps = _custom_answers('0.31', [('lower limit', '10'), ('upper limit', '33.5')],
                            [('lower limit', '12'), ('upper limit', '30')])
    # (an answer that is not valid is not confirmed)
    for text, wrong in (('cooling setpoint applicability upper limit', '9'),
                        ('heating setpoint applicability upper limit', '11')):
        steps.insert(steps.index(next(step for step in steps if step[0] == text)), (text, wrong))
    script = _Script(steps)
    args = prompts.ask_generation_arguments('vrf_ac', ask=script)
    assert script.steps == [] and [args[name] for name in (*COOLING, *HEATING)] == [10, 33.5, 12, 30]
    assert capsys.readouterr().out.count('The upper limit must not be below the lower one.') == 2


def test_the_prompts_take_any_limits_without_a_slope():
    script = _Script(_custom_answers('0', [('lower limit', '10'), ('upper limit', '0')],
                                     [('lower limit', '10'), ('upper limit', '0')]))
    args = prompts.ask_generation_arguments('vrf_ac', ask=script)
    assert script.steps == [] and [args[name] for name in (*COOLING, *HEATING)] == [10, 0, 10, 0]


def test_the_forms_say_the_limits_that_cross_each_other(tmp_path):
    swapped = {name: str(value) for name, value in SWAPPED.items()}
    zone = (ZONE, 'comfort_standard=99, category=80, comfort_mode=3, custom_cooling_lower_limit=33.5, '
                  'custom_cooling_upper_limit=10')
    for read in (forms.add_accis_arguments, forms.setpoint_ems_code_calls):
        with pytest.raises(forms.FormError, match=rf'^{MESSAGE}: '):
            read(_form(tmp_path, comfort_standard=[1, 99], category='3 80', **swapped))
        with pytest.raises(forms.FormError, match=rf"^{MESSAGE} \(zone '{ZONE}'\): "):
            read(_form(tmp_path, zone_arguments=[zone]))
        # Those that change nothing
        for values in (dict(comfort_standard=[1], **swapped), dict(comfort_standard=[99], custom_slope='0', **swapped),
                       dict(comfort_standard=[99], custom_regimes='always: 0.31 17.8 3.5 -3.5 10 33.5 10 33.5',
                            **swapped),
                       dict(comfort_standard=[99])):
            read(_form(tmp_path, category='3 80', **values))
    with pytest.raises(forms.FormError, match='custom_regimes: In the regime 1 of custom_regimes, cooling_lower_limit'):
        forms.parse_custom_regimes('always: 0.31 17.8 3.5 -3.5 40 33.5 10 33.5')
    # The PMV-based setpoints do not use the custom model
    forms.add_accis_arguments(_form(tmp_path, comfort_standard=[99], category='80', setpoint_type='pmv', **swapped))
