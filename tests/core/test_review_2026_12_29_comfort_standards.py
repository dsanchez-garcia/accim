"""Tests for the findings of the review of the comfort standards of 2026-12-29 (``notes/code-review-2026-12-22.md``,
section 7.30): the outdoor temperature with which EnergyPlus sizes the HVAC systems, the setpoints that cross in the
sizing, the models of accim 1.0 and 1.1 whose code is written again, and the mean outdoor temperature of the zones that
change their comfort standard.
"""
import re
import warnings

import numpy as np
import pytest

from accim.sim.ems import outdoor_metric as om
from accim.sim.ems import program_lines as pl
from accim.sim.ems import programs as pr
from accim.sim.ems import setpoint_limits as sl
from accim.sim.ems.inputs import input_programs, read_inputs
from accim.sim.ems.setast import MODULAR_COMFORT_MODES
from accim.sim.preview import outdoor_metrics

from .test_comfort_standards_of_their_papers import _messages, _model_of_accim_1_1
from .test_imac_r import EPW, SAMPLE_IDF, _output_idf, _programs, needs_energyplus, needs_idd

ZONE_1, ZONE_2 = 'Block1:Zone1', 'Block1:Zone2'


@pytest.fixture
def quiet():
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        yield


def _model(folder, monkeypatch, **arguments):
    from accim.sim.accis import load_idf

    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        return load_idf(_output_idf(folder, monkeypatch, (4, 17), (4, 21), 'timestep', **arguments))


def _modify(idf, **arguments):
    """modify_accis, and its warnings."""
    from accim.sim.accis import modify_accis

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        modify_accis(idf, **arguments)
    return _messages(caught)


def _inputs(idf, zone='Block1_Zone1'):
    return read_inputs(input_programs(idf)[zone])


# The sizing of the HVAC systems ---------------------------------------------------------------------------------------

def test_the_mean_of_the_design_day_in_the_programs():
    # The programs of the outdoor metric in the zone sizing calculations: without InitASTvariables nor
    # InitOutdoorMetric, and RMOT and PMOT are 0
    from accim.sim.ems import design_day_mean as ddm
    from accim.sim.ems.erl import ErlProgramSet, variables_in_programs

    programs = {ddm.PROGRAM: ddm.program_lines(), om.PROGRAM: om.building_program_lines(30),
                'Zone': om.zone_program_lines('Z', 30)}
    names = set().union(*variables_in_programs(programs).values())
    assert {name.upper() for name in ddm.VARIABLES} <= {name.upper() for name in names}
    erl = ErlProgramSet(programs, global_variables=names)
    erl.strict = False
    for name, value in (('WarmupFlag', 1), ('CustAST_metric', 2), ('CustAST_alpha', 0.6), ('CustAST_days', 7)):
        erl.set(name, value)

    def day(temperatures, environment=1):
        found = []
        for hour, temperature in enumerate(temperatures):
            for step in range(1, 7):
                for name, value in (('RMOT', 0), ('PMOT', 0), ('Hour', hour), ('ZoneTimeStep', 1 / 6),
                                    ('Minute', 10 * step), ('CurrentEnvironment', environment), ('OutT', temperature)):
                    erl.set(name, value)
                erl.run(ddm.PROGRAM)
                erl.run(om.PROGRAM)
                erl.run('Zone')
                found.append(erl.get('Tout_metric'))
        return found

    summer, winter = [20 + abs(12 - hour) for hour in range(24)], [-4] * 24
    # The first day, the temperature of its first timestep; the next ones, the mean of the design day
    assert set(day(summer)) == {32}
    assert day(summer) == [pytest.approx(np.mean(summer))] * 144
    # EnergyPlus repeats each of them, and each one begins anew
    assert set(day(summer[::-1], 2)) == {31} and day(summer[::-1], 2) == [pytest.approx(np.mean(summer))] * 144
    assert set(day(winter, 3)) == {-4}


def test_the_mean_temperature_of_the_design_days(quiet):
    from accim.sim.accis import load_idf

    idf = load_idf(SAMPLE_IDF)
    [july] = [own for own in idf.idfobjects['SizingPeriod:DesignDay'] if int(own.Month) == 7]
    found = {name: (month, day, mean) for name, month, day, mean in sl._design_days(idf)}
    # 38.2 degC and a range of 17.5 K, with the profile of EnergyPlus (the reference has the 24 multipliers)
    assert found[july.Name] == (7, 15, pytest.approx(38.2 - 17.5 * 12.87 / 24))
    july.DryBulb_Temperature_Range_Modifier_Type = 'TemperatureProfileSchedule'
    assert {name: mean for name, _, _, mean in sl._design_days(idf)}[july.Name] is None


@needs_idd
def test_gb_t_50785_with_a_minimum_that_stops_energyplus(tmp_path, monkeypatch):
    # The cooling setpoint of 4 and 5 is 20 degC (category I) or 18 degC (II) in the cold, so a minimum of 20 or 18 degC
    # stops EnergyPlus on the winter design day, whatever the run period and the climate are
    idf = _model(tmp_path / 'model', monkeypatch, comfort_standard=[4], category=[1])
    messages = _modify(idf, heating_setpoint_minimum=20)
    assert len(messages) == 2 and all(
        'when EnergyPlus sizes the HVAC systems' in message and '20 °C, 20.1 °C in its thermostat' in message
        and '(19.8999 °C) on the design day Winter' in message for message in messages)
    # With the tolerance, 0.2 K below it is the highest minimum that does not cross
    assert not _modify(idf, heating_setpoint_minimum=19.7)
    messages = _modify(idf, comfort_standard=5, category=2, heating_setpoint_minimum=18)
    assert len(messages) == 2 and all('(17.8999 °C) on the design day Winter' in message for message in messages)
    # The highest heating setpoint of 4 is that of the summer design days, 26 degC
    messages = _modify(idf, comfort_standard=4, category=1, heating_setpoint_minimum=15, cooling_setpoint_maximum=26)
    assert len(messages) == 2 and all(
        re.search(r'maximum cooling setpoint \(26 °C, 25\.9 °C in .*\) is at or below the heating setpoint of its '
                  r'comfort model \(26\.1\d* °C\) on the design day Summer', message) for message in messages)


@needs_idd
def test_the_sizing_with_regimes_and_static_setpoints_by_hours(tmp_path, monkeypatch, quiet):
    from accim.sim.arguments import CustomRegime
    from accim.sim.energyplus_api.idf import read_ems

    idf = _model(tmp_path / 'model', monkeypatch, comfort_standard=[13], category=[80])

    def setpoints():
        ems = read_ems(idf)
        found = sl._sizing_setpoints('Block1_Zone1', ems.programs, [sensor[0] for sensor in ems.sensors],
                                     sl._design_days(idf))
        return {name.split()[0] if 'Winter' in name else name[-3:]: values for name, *values in found}

    # AUS Williamson (13): 0.26 T + 15.9 (+3.5 and -3.5 K), between 15 and 30 degC; static heating by hours in mode 1.4
    by_day = setpoints()
    assert by_day['Winter'][0] < by_day['Jul'][0] and by_day['Winter'][1] < by_day['Jul'][1]
    _modify(idf, comfort_standard=13, category=80, comfort_mode=1.4)
    assert setpoints()['Winter'][1] == pytest.approx(20.1, abs=1e-3)
    # A design day whose profile of temperatures is a schedule: only the setpoints that do not depend on its mean
    [winter] = [own for own in idf.idfobjects['SizingPeriod:DesignDay'] if int(own.Month) == 1]
    winter.DryBulb_Temperature_Range_Modifier_Type = 'TemperatureProfileSchedule'
    _modify(idf, comfort_standard=13, category=80, comfort_mode=3)
    assert sorted(setpoints()) == ['Aug', 'Jul', 'Sep']
    _modify(idf, comfort_standard=2, category=80, comfort_mode=0)
    static = setpoints()
    winter.DryBulb_Temperature_Range_Modifier_Type = 'DefaultMultipliers'
    assert len(static) == 4 and setpoints() == static
    # A regime of the custom model below 10 degC outdoors: the winter design day, with the mean outdoor temperature of
    # the EMS or that of EnergyPlus, and all of them in a model of accim 1.1, whose PMOT is 0 when EnergyPlus sizes the
    # HVAC systems
    limits = dict(cooling_lower_limit=-90, cooling_upper_limit=90, heating_lower_limit=-90, heating_upper_limit=90)
    for metric, july in (('rmot_alpha', [25.9, 22.1]), ('pmot', [25.9, 22.1]), ('pmot', [21.9, 18.1])):
        _modify(idf, comfort_standard=99, comfort_mode=3, custom_slope=0, custom_intercept=24, custom_cooling_offset=2,
                custom_heating_offset=-2, custom_outdoor_metric=metric,
                **{f'custom_{name}': value for name, value in limits.items()},
                custom_regimes=[CustomRegime(slope=0, intercept=20, cooling_offset=2, heating_offset=-2,
                                             condition=('metric_below', 10), **limits)])
        if july[0] < 25:
            idf.removeidfobject(idf.getobject('EnergyManagementSystem:Program', 'SetDesignDayMean'))
        by_day = setpoints()
        assert by_day['Winter'] == pytest.approx([21.9, 18.1], abs=1e-3)
        assert by_day['Jul'] == pytest.approx(july, abs=1e-3)


# The models of accim 1.0 and 1.1 --------------------------------------------------------------------------------------

@needs_idd
def test_the_ventilation_setpoint_of_a_model_of_accim_1_1(tmp_path, monkeypatch):
    # ASHRAE 55 with static setpoints has the same setpoints in both versions, but another ventilation setpoint: the
    # comfort temperature then, and the middle of both now
    idf = _model_of_accim_1_1(tmp_path, monkeypatch, 2, 80)
    _modify(idf, comfort_mode=0)
    assert _programs(idf)['SetVST'] == list(pl.SET_VST_OF_EARLIER_VERSIONS)
    assert pr.standards_with_other_ventilation_setpoint(idf, {2: [0]}) == {2}
    assert pr.standards_with_other_ventilation_setpoint(idf, {2: [3], 1: [3], 7: [2]}) == set()
    assert pr.standards_with_other_ventilation_setpoint(idf, {4: [3], 13: [3]}) == {4, 13}
    [message] = _modify(idf, zone_arguments={ZONE_2: {'comfort_standard': 1, 'category': 2, 'comfort_mode': 3}})
    assert 'The ventilation setpoint of the zones of INT ASHRAE55 (2) is not the same either' in message
    assert 'so the setpoints of the other zones' not in message
    assert 'elseif ComfMod < 1' in _programs(idf)['SetVST']
    # Nothing changes, and nothing is said, in a second call; nor with the ventilation controls 1 and 3, whose
    # ventilation setpoint is the heating setpoint in both versions
    assert not _modify(idf, zone_arguments={ZONE_2: {'comfort_standard': 7, 'category': 80, 'comfort_mode': 3}})
    (tmp_path / 'other').mkdir()
    other = _model_of_accim_1_1(tmp_path / 'other', monkeypatch, 2, 80)
    _modify(other, comfort_mode=0, ventilation_control=1)
    assert not _modify(other, zone_arguments={ZONE_2: {'comfort_standard': 1, 'category': 2, 'comfort_mode': 3}})
    # The automatic opening (4) has the ventilation setpoint of the control 0 (before 2027-01-01, nothing was said)
    (tmp_path / 'automatic').mkdir()
    automatic = _model_of_accim_1_1(tmp_path / 'automatic', monkeypatch, 2, 80)
    _modify(automatic, comfort_mode=0, ventilation_control=4)
    [message] = _modify(automatic, zone_arguments={ZONE_2: {'comfort_standard': 1, 'category': 2, 'comfort_mode': 3}})
    assert 'The ventilation setpoint of the zones of INT ASHRAE55 (2) is not the same either' in message


def _without(idf, number, mode=None, category=None):
    """Take away a comfort mode (or a category of it) of the subprograms of a comfort standard, as in accim 1.1."""
    for program in idf.idfobjects['EnergyManagementSystem:Program']:
        if program.Name.startswith(f'SetAST_CS{number}_'):
            lines = pr.get_program_lines(program)
            if category is None:
                lines = [line.replace(f'ComfMod == {mode}', 'ComfMod == 9') for line in lines]
            else:
                lines = [line.replace(f'CAT=={category}', 'CAT==999').replace(f'CAT == {category}', 'CAT == 999')
                         for line in lines]
            pr.set_program_lines(program, lines)


@needs_idd
@pytest.mark.parametrize('number, given', [
    (11, {'category': 80, 'comfort_mode': 0}), (7, {'category': 85, 'comfort_mode': 2})], ids=['11', '7'])
def test_the_combinations_that_accim_1_1_did_not_have(tmp_path, monkeypatch, number, given):
    # Its code for them does not set the setpoints, and EnergyPlus stops ("ACST ... has not been initialized")
    idf = _model(tmp_path / 'model', monkeypatch, comfort_standard=[number], category=[80])
    assert pr.standards_without_setpoints(idf) == set()
    _without(idf, number, **({'mode': 0} if number == 11 else {'category': 85}))
    assert pr.standards_without_setpoints(idf) == set()
    assert pr.standards_without_setpoints(idf, [{'ComfStand': number, 'CAT': given['category'],
                                                 'ComfMod': given['comfort_mode']}]) == {number}
    before = _programs(idf)
    _modify(idf, **given)
    assert pr.standards_without_setpoints(idf) == set() and _programs(idf) != before
    # The parametric module changes the category and the comfort mode one after the other
    pytest.importorskip('besos')
    from accim.parametric_and_optimisation.funcs_for_besos import param_accis

    _modify(idf, category=80, comfort_mode=3)
    _without(idf, number, **({'mode': 0} if number == 11 else {'category': 85}))
    param_accis.modify_CAT(idf, given['category'])
    param_accis.modify_ComfMod(idf, given['comfort_mode'])
    assert pr.standards_without_setpoints(idf) == set()


def test_every_combination_sets_its_setpoints():
    # The check does not take any combination of this version for one without setpoints
    from accim.sim.ems.setast import subprograms
    from accim.sim.standards import COMFORT_STANDARDS

    for number, modes in MODULAR_COMFORT_MODES.items():
        standard = COMFORT_STANDARDS[number]
        code = tuple((name, tuple(lines)) for name, lines in subprograms({number}).items())
        for mode in standard.comfort_modes or modes:
            for category in standard.categories or (0,):
                inputs = (('ComfStand', number), ('CAT', category), ('ComfMod', mode))
                assert pr._set_setpoints(code, inputs), inputs


# The mean outdoor temperature of the zones that change their comfort standard -----------------------------------------

CUSTOM = dict(custom_slope=0.3, custom_intercept=18, custom_cooling_offset=3, custom_heating_offset=-3,
              custom_cooling_upper_limit=30, custom_cooling_lower_limit=10, custom_heating_upper_limit=30,
              custom_heating_lower_limit=10)


def _first_running_mean(idf, zone):
    """The value of the weather file with which the running mean of a zone begins."""
    [line] = [line for line in _programs(idf)[f'SetOutdoorMetric_{zone}']
              if re.match(rf'set RMOTa_{zone} = -?\d', line)]
    return float(line.split('=')[1])


def _running_mean_of_17_april(alpha):
    return float(outdoor_metrics(EPW, alpha=alpha, frequency='daily')['RMOT'].iloc[31 + 28 + 31 + 17 - 1])


@needs_idd
def test_the_running_mean_of_another_alpha_begins_with_its_value(tmp_path, monkeypatch):
    idf = _model(tmp_path / 'model', monkeypatch, comfort_standard=[9], category=[80], epw=str(EPW))
    assert _first_running_mean(idf, 'Block1_Zone1') == pytest.approx(_running_mean_of_17_april(0.8), abs=1e-4)
    # A zone gets BRA Rupp NV (15), with an alpha of 0.6, without the weather file
    assert not _modify(idf, zone_arguments={ZONE_2: {'comfort_standard': 15, 'category': 80, 'comfort_mode': 2}})
    assert abs(_running_mean_of_17_april(0.6) - _running_mean_of_17_april(0.8)) > 0.1
    assert _first_running_mean(idf, 'Block1_Zone2') == pytest.approx(_running_mean_of_17_april(0.6), abs=1e-4)
    assert _first_running_mean(idf, 'Block1_Zone1') == pytest.approx(_running_mean_of_17_april(0.8), abs=1e-4)
    # And JPN Rijal (3) after it, with 0.8 again: less than 0.01 K from the value of the whole weather file
    assert not _modify(idf, zone_arguments={ZONE_2: {'comfort_standard': 3, 'category': 80, 'comfort_mode': 3}})
    assert _first_running_mean(idf, 'Block1_Zone2') == pytest.approx(_running_mean_of_17_april(0.8), abs=1e-2)


@needs_idd
def test_the_running_mean_of_the_parameter_custom_alpha(tmp_path, monkeypatch, quiet):
    pytest.importorskip('besos')
    from accim.parametric_and_optimisation.funcs_for_besos import param_accis

    idf = _model(tmp_path / 'model', monkeypatch, comfort_standard=[99], custom_outdoor_metric='rmot_alpha',
                 epw=str(EPW), **CUSTOM)
    param_accis.modify_CustAST_alpha(idf, 0.7)
    for zone in ('Block1_Zone1', 'Block1_Zone2'):
        assert _first_running_mean(idf, zone) == pytest.approx(_running_mean_of_17_april(0.7), abs=1e-3)


@needs_idd
def test_the_custom_model_does_not_inherit_the_mean_of_the_comfort_standard(tmp_path, monkeypatch):
    custom = dict(comfort_standard=99, comfort_mode=3, **CUSTOM)
    idf = _model(tmp_path / 'model', monkeypatch, comfort_standard=[3], category=[80], epw=str(EPW))

    def metric():
        inputs = _inputs(idf)
        return tuple(inputs.get(name, default) for name, default in zip(om.INPUTS, (0, 0.8, 30)))

    assert metric() == (2, 0.8, 30)
    # JPN Rijal, whose mean is that of the weather file: the custom model has its default, 'pmot'
    assert not _modify(idf, **custom)
    assert metric() == (0, 0.8, 30) and not om.has_outdoor_metric_code(idf)
    # To another comfort standard whose code the model already has, and back, without the weather file: its values stay
    for number, epw in ((2, str(EPW)), (3, str(EPW)), (2, None)):
        _modify(idf, comfort_standard=number, category=80, comfort_mode=3, epw=epw)
    assert metric() == (0, 0.8, 30) and om.begins_with_weather_file(idf)
    assert not _modify(idf, comfort_standard=3, category=90, comfort_mode=3)
    assert metric() == (2, 0.8, 30) and om.begins_with_weather_file(idf)
    # AUS Williamson (13: alpha 0.65 and 7 days), with an outdoor metric in the call without its alpha or its days
    for given, wanted in ((dict(custom_outdoor_metric='rmot_alpha'), (2, 0.8, 30)),
                          (dict(custom_outdoor_metric='ndrm'), (5, 0.8, 30)),
                          (dict(custom_outdoor_metric='ndrm', custom_days=14), (5, 0.8, 14))):
        _modify(idf, comfort_standard=13, category=80, comfort_mode=3, epw=str(EPW))
        assert metric() == (2, 0.65, 7)
        _modify(idf, **custom, **given, epw=str(EPW))
        assert metric() == wanted, given


@needs_idd
def test_a_call_that_fails_leaves_the_setpoints_of_the_model(tmp_path, monkeypatch):
    idf = _model(tmp_path / 'model', monkeypatch, comfort_standard=[2], category=[80])
    before = {name: lines for name, lines in _programs(idf).items() if name.startswith('SetAST')}
    for run_period in list(idf.idfobjects['RunPeriod']):
        idf.removeidfobject(run_period)
    with pytest.raises(ValueError, match='RunPeriod'):
        _modify(idf, comfort_standard=9, category=80, epw=str(EPW))
    assert {name: lines for name, lines in _programs(idf).items() if name.startswith('SetAST')} == before
    # The model takes another call, which does not say that it is of an earlier version
    assert not any('earlier version' in message for message in _modify(idf, comfort_standard=9, category=80))


# EnergyPlus -----------------------------------------------------------------------------------------------------------

@needs_energyplus
def test_the_size_of_the_hvac_systems_is_that_of_the_design_day(tmp_path, monkeypatch):
    # GB/T 50785 (4, category I): with 0 degC outdoors, its cooling setpoint is 20 degC, and 28 degC on the summer
    # design days. The custom model with those constant setpoints needs the same cooling
    from .test_imac_r import _run_energyplus

    def loads(name, **arguments):
        folder = tmp_path / name
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            model = _output_idf(folder, monkeypatch, (7, 10), (7, 10), 'timestep', **arguments)
        _run_energyplus(model, folder / 'out')
        lines = (folder / 'out' / 'run.eio').read_text(errors='replace').splitlines()
        return [float(line.split(',')[3]) for line in lines
                if line.strip().startswith('Zone Sizing Information') and ', Cooling,' in line]

    custom = dict(comfort_standard=[99], comfort_mode=[3], custom_slope=0, custom_cooling_offset=1,
                  custom_heating_offset=-1, custom_cooling_upper_limit=90, custom_cooling_lower_limit=-90,
                  custom_heating_upper_limit=90, custom_heating_lower_limit=-90)
    found = loads('standard', comfort_standard=[4], category=[1], epw=str(EPW))
    assert len(found) == 2 and found == pytest.approx(loads('constant', custom_intercept=27, **custom), rel=1e-3)
