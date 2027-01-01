"""The EMS code of the comfort standards that a model has, the outdoor metrics that begin with the weather file and the
occupants whose comfort the EMS reads, without EnergyPlus (the models, in ``_eppy_idd.py``; their EMS, run by
``_accis_run.py``)."""
from types import SimpleNamespace

import pytest

from ._accis_run import AccisRun
from ._eppy_idd import accis_model, sample_model

ONE, TWO = 'Block1_Zone1', 'Block1_Zone2'
ZONE_1, ZONE_2 = 'Block1:Zone1', 'Block1:Zone2'
NEAR = dict(abs=1e-3)


def _modify(idf, **arguments):
    from accim.sim.accis import modify_accis

    modify_accis(idf, **arguments)
    return idf


def _standards_with_code(idf):
    from accim.sim.ems.setast import subprogram_comfort_standard

    return {subprogram_comfort_standard(program.Name)
            for program in idf.idfobjects['EnergyManagementSystem:Program']} - {None}


# ----------------------------------------------------------------------------------------------------------
# The code of the comfort standards of the zones
# ----------------------------------------------------------------------------------------------------------

def test_the_models_with_the_code_of_their_comfort_standards_only():
    """As the output IDFs of AddAccis. A zone that changes its comfort standard gets its code, and the others keep
    theirs."""
    from accim.sim.ems.inputs import input_programs, read_inputs
    from accim.sim.ems.programs import set_comfort_standard_code

    idf = _modify(accis_model('vrf_ac'), comfort_mode=3, zone_arguments={
        ONE: dict(comfort_standard=1, category=2), TWO: dict(comfort_standard=2, category=80)})
    set_comfort_standard_code(idf, [1, 2])
    assert _standards_with_code(idf) == {1, 2}
    assert not {'StaticAHST', 'StaticACST'} & set(read_inputs(input_programs(idf)[ONE]))
    run = AccisRun(idf).step(rmot=20, pmot=15, operative=27)
    assert run.thermostat(ONE) == pytest.approx((21.5, 28.3), **NEAR)
    assert run.thermostat(TWO) == pytest.approx((19.05, 25.85), **NEAR)
    hours = [run.output(f'Discomfortable Applicable Hot Hours_{zone}') for zone in (ONE, TWO)]
    assert hours == pytest.approx([0, 1 / 6])
    # ISO 7730, category B, in winter: 22 ± 2 °C
    _modify(idf, zone_arguments={ONE: dict(comfort_standard=22, category=2, comfort_mode=0)})
    assert _standards_with_code(idf) == {1, 2, 22}
    run = AccisRun(idf).step(rmot=20, pmot=15)
    assert run.thermostat(ONE) == pytest.approx((20.1, 23.9), **NEAR)
    assert run.thermostat(TWO) == pytest.approx((19.05, 25.85), **NEAR)


def test_a_zone_gets_the_code_of_this_version_if_that_of_the_model_gives_it_no_setpoints():
    """IND Dhaka had no comfort mode 0 before accim 1.2.0: EnergyPlus stops without the setpoints of a zone."""
    from accim.sim.ems.program_lines import for_comfort_mode
    from accim.sim.ems.programs import get_program_lines, set_program_lines

    idf = _modify(accis_model('vrf_ac'), comfort_standard=11, category=80, comfort_mode=3)
    expected = AccisRun(_modify(idf, comfort_mode=0)).step(pmot=20).thermostat(ONE)
    assert expected == pytest.approx((20 * 0.078 + 23.25 - 2.72 + 0.1, 20 * 0.078 + 23.25 + 2.72 - 0.1), **NEAR)
    _modify(idf, comfort_mode=3)
    for program in idf.idfobjects['EnergyManagementSystem:Program']:
        if program.Name.startswith('SetAST_CS11_'):
            lines = for_comfort_mode(get_program_lines(program), 3)
            set_program_lines(program, ['if ComfMod == 3', *lines, 'endif'] if lines else ['return'])
    _modify(idf, comfort_mode=0)
    assert AccisRun(idf).step(pmot=20).thermostat(ONE) == expected


def test_a_zone_keeps_the_outdoor_metric_that_is_not_that_of_the_comfort_standard_that_it_leaves():
    """The custom model takes the mean of 7 days of IND IMAC R 7DRM for that of a zone that had it, and not its own."""
    from accim.sim.ems.standard_lines import DEFAULT_METRIC_INPUTS, left_metric_inputs, own_metric_inputs

    of_the_standard = own_metric_inputs(9)
    assert left_metric_inputs(9, 99, of_the_standard) == DEFAULT_METRIC_INPUTS
    for name, value in (('CustAST_days', 15), ('CustAST_alpha', 0.55), ('CustAST_metric', 1)):
        assert of_the_standard[name] != value
        assert left_metric_inputs(9, 99, {**of_the_standard, name: value}) is None


# ----------------------------------------------------------------------------------------------------------
# The outdoor metrics that begin with the weather file
# ----------------------------------------------------------------------------------------------------------

FIRST = 121  # 1 May


@pytest.fixture(scope='module')
def epw(tmp_path_factory):
    """A weather file 0.1 K warmer each day: 0.1 x the day of the year in all its hours. Then the running mean with α
    lags 1/(1 - α) days, and the mean of N days, (N + 1)/2."""
    from datetime import date, timedelta

    path = tmp_path_factory.mktemp('weather') / 'ramp.epw'
    days = [date(2007, 1, 1) + timedelta(days=n) for n in range(365)]
    path.write_text('\n'.join([f'HEADER {n}' for n in range(8)] + [
        f'2007,{day.month},{day.day},{hour},60,flags,{0.1 * number:.1f},8.8,86'
        for number, day in enumerate(days, start=1) for hour in range(1, 25)]) + '\n', encoding='utf-8')
    return path


def _from_may(idf):
    run_period, = idf.idfobjects['RunPeriod']
    run_period.Begin_Month, run_period.Begin_Day_of_Month = 5, 1


def test_the_outdoor_metrics_begin_with_the_weather_file(epw):
    custom = dict(comfort_standard=99, custom_slope=0.5, custom_intercept=10, custom_cooling_offset=3,
                  custom_heating_offset=-3, custom_cooling_upper_limit=33, custom_cooling_lower_limit=5,
                  custom_heating_upper_limit=33, custom_heating_lower_limit=5)
    idf = _modify(accis_model('vrf_ac', _from_may), category=80, comfort_mode=3, epw=epw, zone_arguments={
        ONE: dict(**custom, custom_outdoor_metric='rmot_alpha', custom_alpha=0.8),
        TWO: dict(**custom, custom_outdoor_metric='ndrm', custom_days=35)})

    def check(model, lag, of_custom_model):
        run = AccisRun(model, timesteps=1)
        for day in range(FIRST, FIRST + 3):
            run.steps([day], rmot=0, pmot=0, outdoor=0.1 * day)
            expected = {ONE: 0.1 * (day - lag), TWO: 0.1 * (day - 18)}
            for zone, metric in expected.items():
                assert run.output(f'Tout_metric_{zone}') == pytest.approx(metric, **NEAR)
            for zone in of_custom_model:
                comfort_temperature = 0.5 * expected[zone] + 10
                assert run.output(f'Comfort Temperature_{zone}') == pytest.approx(comfort_temperature, **NEAR)

    check(idf, 5, (ONE, TWO))
    # BRA Rupp NV has another α, 0.6. Without the weather file: the model has the means of 35 days of it
    _modify(idf, zone_arguments={ONE: dict(comfort_standard=15)})
    check(idf, 2.5, (TWO,))


def test_the_running_mean_of_jpn_rijal_is_that_of_the_weather_file(epw):
    """And the one of EnergyPlus, which begins too low, without the weather file."""
    arguments = dict(comfort_standard=3, category=80, comfort_mode=3)
    without = AccisRun(_modify(accis_model('vrf_ac', _from_may), **arguments), timesteps=1)
    without.step(day=FIRST, hour=1, rmot=0.1 * (FIRST - 5), outdoor=12)
    run = AccisRun(_modify(accis_model('vrf_ac', _from_may), **arguments, epw=epw), timesteps=1)
    run.step(day=FIRST, hour=0, rmot=0, outdoor=12)
    run.step(day=FIRST, hour=1, rmot=0, outdoor=12)
    assert run.thermostat(ONE) == pytest.approx(without.thermostat(ONE), **NEAR)
    name = f'Comfort Temperature_{ONE}'
    assert run.output(name) == pytest.approx(without.output(name), **NEAR)


# ----------------------------------------------------------------------------------------------------------
# The occupants
# ----------------------------------------------------------------------------------------------------------

def _comfort_models(people):
    return [value for n in range(1, 6) if (value := getattr(people, f'Thermal_Comfort_Model_{n}_Type'))]


def test_the_comfort_model_that_the_ems_reads_stays_in_the_occupants():
    """EnergyPlus stops with the sensor of an output that the occupants do not have."""
    from accim.sim.people import set_comfort_models

    idf = sample_model()
    for people in idf.idfobjects['People']:
        people.Thermal_Comfort_Model_1_Type, people.Thermal_Comfort_Model_2_Type = 'Pierce', 'KSU'
    idf.newidfobject('EnergyManagementSystem:Sensor', Name='SET',
                     OutputVariable_or_OutputMeter_Index_Key_Name=idf.idfobjects['People'][0].Name,
                     OutputVariable_or_OutputMeter_Name='Zone Thermal Comfort Pierce Model Standard Effective '
                                                        'Temperature')
    for setpoint_type, fanger in (('temperature', []), ('pmv', ['Fanger'])):
        set_comfort_models(SimpleNamespace(idf=idf, setpoint_type=setpoint_type, log=lambda *lines: None))
        for people in idf.idfobjects['People']:
            assert _comfort_models(people) == ['AdaptiveASH55', 'AdaptiveCEN15251', *fanger, 'Pierce']


def test_a_comfort_model_of_the_occupants_of_a_zone():
    from accim.sim.people import add_thermal_comfort_model

    idf = sample_model()
    before = {people.Name: _comfort_models(people) for people in idf.idfobjects['People']}
    add_thermal_comfort_model(idf, 'pierce', zones=[ZONE_1.upper()])
    added = {people.Zone_or_ZoneList_Name for people in idf.idfobjects['People']
             if _comfort_models(people) == before[people.Name] + ['Pierce']}
    same = {people.Zone_or_ZoneList_Name for people in idf.idfobjects['People']
            if _comfort_models(people) == before[people.Name]}
    assert ([zone.upper() for zone in added], [zone.upper() for zone in same]) == ([ZONE_1.upper()], [ZONE_2.upper()])


def test_the_outputs_of_the_comfort_models_of_the_occupants():
    """At the frequencies of the outputs of the EMS of the model, and without a clothing insulation schedule with the
    dynamic clothing model only."""
    from accim.sim.people import add_thermal_comfort_outputs

    idf = sample_model()
    idf.newidfobject('EnergyManagementSystem:OutputVariable', Name='Mine', EMS_Variable_Name='Mine')
    for frequency in ('Daily', 'Timestep'):
        idf.newidfobject('Output:Variable', Key_Value='*', Variable_Name='Mine', Reporting_Frequency=frequency)
    for people in idf.idfobjects['People']:
        people.Clothing_Insulation_Schedule_Name = ''
    with pytest.raises(ValueError, match='Clothing Insulation Schedule Name'):
        add_thermal_comfort_outputs(idf)
    for people in idf.idfobjects['People']:
        people.Clothing_Insulation_Calculation_Method = 'DynamicClothingModelASHRAE55'
    add_thermal_comfort_outputs(idf)
    requested = {(str(output.Key_Value).upper(), output.Reporting_Frequency)
                 for output in idf.idfobjects['Output:Variable'] if 'Pierce Model Standard' in output.Variable_Name
                 and output.Variable_Name.endswith('Temperature')}
    assert requested == {(people.Name.upper(), frequency) for people in idf.idfobjects['People']
                         for frequency in ('Daily', 'Timestep')}
