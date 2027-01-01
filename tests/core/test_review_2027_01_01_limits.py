"""The warnings of the minimum and maximum setpoints that cross those of the comfort model, without EnergyPlus (the
model, in ``_eppy_idd.py``): which ones, on how many days and from which one (``accim.sim.ems.setpoint_limits``)."""
import re

import pytest

from ._eppy_idd import accis_model

ONE, TWO = 'Block1_Zone1', 'Block1_Zone2'


def _extreme(message, text):
    """The setpoint of the comfort model that a warning gives with a text."""
    found = re.search(text.replace('{}', r'(\d+\.?\d*)'), message)
    assert found, message
    return pytest.approx(float(found.group(1)), abs=1e-3)


@pytest.fixture(scope='module')
def epw(tmp_path_factory):
    """A weather file with 15 °C in all the hours of the year."""
    from datetime import date, timedelta

    days = [date(2007, 1, 1) + timedelta(days=n) for n in range(365)]
    path = tmp_path_factory.mktemp('weather') / 'constant.epw'
    path.write_text('\n'.join([f'HEADER {n}' for n in range(8)] + [
        f'2007,{day.month},{day.day},{hour},60,flags,15.0,8.8,86' for day in days for hour in range(1, 25)]) + '\n',
        encoding='utf-8')
    return path


def test_the_days_on_which_a_minimum_or_a_maximum_crosses_the_setpoints_of_the_comfort_model(epw, recwarn):
    """Those of ISO 7730, category B: 22 ± 2 °C and, from 1 May, 24.5 ± 1.5 °C, with a tolerance of 0.1 K."""
    from accim.sim.accis import modify_accis
    from accim.sim.ems.setpoint_limits import warn_crossed_setpoint_limits

    def from_25_april_to_5_may(idf):
        run_period, = idf.idfobjects['RunPeriod']
        run_period.Begin_Month, run_period.Begin_Day_of_Month = 4, 25
        run_period.End_Month, run_period.End_Day_of_Month = 5, 5

    idf = accis_model('vrf_ac', from_25_april_to_5_may)
    modify_accis(idf, comfort_standard=22, category=2, comfort_mode=0, zone_arguments={
        ONE: dict(heating_setpoint_minimum=24), TWO: dict(cooling_setpoint_maximum=23)})
    of_the_maximum, of_the_minimum = sorted(warn_crossed_setpoint_limits(idf, epw), key=lambda text: ONE in text)
    assert ONE in of_the_minimum and '(24 °C, 24.1 °C in its thermostat with the tolerance)' in of_the_minimum
    assert 23.9 == _extreme(of_the_minimum, r'the cooling setpoint .* \(as low as {} °C\) on 6 days, the first 25/04')
    assert TWO in of_the_maximum and '(23 °C, 22.9 °C in its thermostat with the tolerance)' in of_the_maximum
    assert 23.1 == _extreme(of_the_maximum, r'the heating setpoint .* \(as high as {} °C\) on 5 days, the first 01/05')


def test_a_maximum_that_crosses_the_setpoints_of_the_comfort_model_on_a_design_day(recwarn):
    """The mean of the profile of the design days is 53.6 % of their daily range below their maximum (Input Output
    Reference, DefaultMultipliers): 27.275 °C with 38 °C and 20 K. The heating setpoint of EN 16798-1, category II, is
    0.33 x 27.275 + 14.8 °C: 23.9 °C with the tolerance."""
    from accim.sim.accis import modify_accis
    from accim.sim.ems.setpoint_limits import warn_crossed_setpoint_limits

    def hot(idf):
        for design_day in idf.idfobjects['SizingPeriod:DesignDay']:
            design_day.Maximum_DryBulb_Temperature, design_day.Daily_DryBulb_Temperature_Range = 38, 20

    idf = accis_model('vrf_ac', hot)
    modify_accis(idf, comfort_standard=1, category=2, comfort_mode=3, cooling_setpoint_maximum=23)
    messages = warn_crossed_setpoint_limits(idf)
    assert len(messages) == 2
    for message in messages:
        assert 0.33 * 27.275 + 14.9 == _extreme(message, r'the heating setpoint .* \({} °C\) on the design day')
    modify_accis(idf, cooling_setpoint_maximum=25)
    assert warn_crossed_setpoint_limits(idf) == []
