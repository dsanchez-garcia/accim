"""Tests for accim.sim.preview (proposal E1): the outdoor temperatures of reference of the adaptive comfort models, the
running means of EnergyPlus, and the setpoints of the ACCIS calculated without EnergyPlus.

The formulas are those of EN 16798-1:2019 (B.1, B.2), ASHRAE 55-2020 (5.4.2.1), van der Linden et al. (2006) and the
Engineering Reference of EnergyPlus 25.2 (19.1), as in section 11.4 of the proposals of 1.2.0. The unit tests use
weather files with made-up temperatures; the last tests simulate output IDFs of AddAccis with EnergyPlus 25.1 and
compare its hourly and timestep outputs with compute_setpoints (they found, on 2026-11-09, that EnergyPlus starts the
running mean of CEN 15251 with equation 19.82 without dividing it by 1 - alpha^7, that the daily means of the simulated
days are those of the first timestep of each hour, and that the EMS reads the running means of the previous day at the
first timestep of each day).
"""
import shutil
import subprocess
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from accim.energyplus import find_energyplus, idd_path
from accim.sim.preview import (
    ENERGYPLUS_CEN15251_ALPHA,
    compute_setpoints,
    energyplus_running_means,
    outdoor_metrics,
    plot_setpoints,
    read_epw_dry_bulb,
    read_stat_monthly_means,
    stat_file_of,
)
from accim.utils import get_setpoint_ems_code, get_setpoint_ems_programs

REPO = Path(__file__).resolve().parents[2]
SAMPLE_IDF = (REPO / 'accim' / 'sample_files' / 'sample IDFs' / 'input_IDFs'
              / 'TestModel_onlyGeometryForVRFsystem_2zones_CalcVent_V2510.idf')
EPW = REPO / 'Seville_Present.epw'
DAYS = 365


def _write_epw(path, temperatures):
    """A weather file with the hourly dry-bulb temperatures given (one value per hour, 8760), and the header lines."""
    dates = pd.date_range('2007-01-01', periods=DAYS, freq='D')
    lines = [f'HEADER {n}' for n in range(8)]
    for number, temperature in enumerate(temperatures):
        day, hour = divmod(number, 24)
        date = dates[day]
        lines.append(f'2007,{date.month},{date.day},{hour + 1},60,flags,{float(temperature)!r},8.8,86')
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return path


def _write_leap_epw(path, observed=None):
    """A weather file of the 366 days of a leap year, with 29 February, whose hourly temperature is the position of its
    day in the file (0 to 365; 29 February, 59), with the line 'HOLIDAYS/DAYLIGHT SAVINGS' of LeapYear Observed
    ``observed`` ('Yes' or 'No') in its header, if given."""
    dates = pd.date_range('2008-01-01', periods=366, freq='D')
    lines = [f'HEADER {n}' for n in range(8)]
    if observed is not None:
        lines[4] = f'HOLIDAYS/DAYLIGHT SAVINGS,{observed},0,0,0'
    for day, date in enumerate(dates):
        lines.extend(f'2008,{date.month},{date.day},{hour},60,flags,{float(day)!r},8.8,86' for hour in range(1, 25))
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return path


def _temperatures(seed=1):
    """Hourly temperatures with a yearly and a daily cycle and noise."""
    rng = np.random.default_rng(seed)
    hours = np.arange(DAYS * 24)
    return (15 + 8 * np.sin(2 * np.pi * (hours / 24 - 110) / DAYS) + 5 * np.sin(2 * np.pi * (hours % 24 - 9) / 24)
            + rng.normal(0, 1.5, len(hours))).round(1)


#: The daily averages of each month of the .stat files of the tests (made up, far from those of Seville in winter)
STAT_MEANS = [12.3, 14.6, 16.2, 18.4, 21.7, 25.9, 28.8, 28.4, 25.1, 20.6, 15.8, 12.9]
#: The .stat file of the weather file of Golden (Colorado) of EnergyPlus 25.1, and its line 'Daily Avg'
GOLDEN_STAT = Path(idd_path('25.1')).parent / 'WeatherData' / 'USA_CO_Golden-NREL.724666_TMY3.stat'
GOLDEN_MEANS = [1.1, -1.3, 3.2, 8.4, 13.1, 18.8, 20.8, 21.5, 17.0, 9.4, 2.6, 1.8]


def _write_stat(path, means=STAT_MEANS):
    """A .stat file with the monthly statistics of the dry-bulb temperatures as the weather files of EnergyPlus and the
    Future Weather Generator have them: the line of the daily averages is the 8th after the title, with tabs."""
    months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

    def row(name, values):
        return f' \t{name}\t' + '\t'.join(values) + '\t'

    lines = ['Statistics for a test location', '', ' - Monthly Statistics for Dry Bulb temperatures \u00b0C',
             row('           ', months), row('Maximum ', [' 30.0'] * 12), row(' Day:Hour', [' 1:15'] * 12), '',
             row('Minimum ', ['  1.0'] * 12), row(' Day:Hour', [' 2:06'] * 12), '',
             row('Daily Avg', [f'{mean:.1f}  ' for mean in means]), '',
             ' - Monthly Statistics for Dew Point temperatures \u00b0C']
    path.write_text('\n'.join(lines) + '\n', encoding='latin-1')
    return path


@pytest.fixture
def epw(tmp_path):
    return _write_epw(tmp_path / 'weather.epw', _temperatures())


def test_read_epw_dry_bulb(epw, tmp_path):
    data = read_epw_dry_bulb(epw)
    assert list(data.columns) == ['month', 'day', 'hour', 'dry_bulb']
    assert len(data) == 8760 and data['hour'].tolist()[:25] == list(range(1, 25)) + [1]
    # The records must be whole days of hours 1 to 24
    _write_epw(tmp_path / 'short.epw', _temperatures()[:8760])
    lines = (tmp_path / 'short.epw').read_text().splitlines()
    (tmp_path / 'short.epw').write_text('\n'.join(lines[:-1]) + '\n')
    with pytest.raises(ValueError, match='whole days'):
        read_epw_dry_bulb(tmp_path / 'short.epw')


def test_read_epw_dry_bulb_with_a_header_that_is_not_utf8(epw, tmp_path):
    # The headers of many weather files have the names of their location in another encoding (Latin-1, as the
    # Seville.epw of the sample files of accim): the records are read all the same
    lines = epw.read_text(encoding='utf-8').splitlines()
    lines[0] = 'LOCATION,Sevilla,Andalucía,ESP'
    latin = tmp_path / 'latin.epw'
    latin.write_bytes(('\n'.join(lines) + '\n').encode('latin-1'))
    pd.testing.assert_frame_equal(read_epw_dry_bulb(latin), read_epw_dry_bulb(epw))
    pd.testing.assert_frame_equal(outdoor_metrics(latin), outdoor_metrics(epw))


def test_outdoor_metrics_of_a_constant_temperature(tmp_path):
    metrics = outdoor_metrics(_write_epw(tmp_path / 'constant.epw', [15.0] * 8760), alpha=0.7, days=10)

    for name in ('daily_mean', 'RMOT', 'RMOT_7day', 'PMOT_n', 'Te_ref_nl', 'monthly_mean'):
        assert metrics[name].to_numpy() == pytest.approx(15.0), name
    assert metrics.attrs == {'alpha': 0.7, 'days': 10}


def test_outdoor_metrics_formulas(epw):
    hourly = outdoor_metrics(epw, alpha=0.8, days=30)
    daily = outdoor_metrics(epw, alpha=0.8, days=30, frequency='daily')
    temperatures = _temperatures().reshape(DAYS, 24)
    mean = temperatures.mean(axis=1)

    def previous(values, day, k):
        return values[(day - k) % DAYS]

    assert len(hourly) == 8760 and len(daily) == DAYS
    assert hourly['Tout'].to_numpy() == pytest.approx(_temperatures())
    assert hourly['datetime'].iloc[0] == pd.Timestamp('2007-01-01 01:00')
    assert hourly['datetime'].iloc[-1] == pd.Timestamp('2008-01-01 00:00')
    assert daily['date'].iloc[40] == pd.Timestamp('2007-02-10')
    for day in (0, 3, 40, 200, 364):
        assert daily['daily_mean'][day] == pytest.approx(mean[day])
        # EN 16798-1 (B.1), as an infinite sum of the previous days (the year repeats)
        rmot = (1 - 0.8) * sum(0.8 ** (k - 1) * previous(mean, day, k) for k in range(1, 20 * DAYS))
        assert daily['RMOT'][day] == pytest.approx(rmot, abs=1e-9)
        # EN 16798-1 (B.2)
        weights = [1, 0.8, 0.6, 0.5, 0.4, 0.3, 0.2]
        rmot_7day = sum(w * previous(mean, day, k) for k, w in enumerate(weights, 1)) / 3.8
        assert daily['RMOT_7day'][day] == pytest.approx(rmot_7day)
        # ASHRAE 55-2020 (5.4.2.1): the arithmetic mean of the 30 previous days
        assert daily['PMOT_n'][day] == pytest.approx(np.mean([previous(mean, day, k) for k in range(1, 31)]))
        # van der Linden et al. (2006), with the mean of the maximum and the minimum of each day
        middle = (temperatures.max(axis=1) + temperatures.min(axis=1)) / 2
        te_ref = sum(w * previous(middle, day, k) for k, w in enumerate([1, 0.8, 0.4, 0.2])) / 2.4
        assert daily['Te_ref_nl'][day] == pytest.approx(te_ref)
        # The hourly rows of the day have the values of the day
        assert hourly['RMOT'][24 * day:24 * day + 24].to_numpy() == pytest.approx(daily['RMOT'][day])
    january = temperatures[:31].mean()
    assert daily['monthly_mean'][0] == pytest.approx(january) and daily['monthly_mean'][30] == pytest.approx(january)


@pytest.mark.parametrize('arguments, message', [
    (dict(alpha=0), 'alpha must be'), (dict(alpha=1), 'alpha must be'), (dict(alpha='0.8'), 'alpha must be'),
    (dict(days=0), 'days must be'), (dict(days=366), 'days must be'), (dict(days=7.5), 'days must be'),
    (dict(frequency='weekly'), 'frequency must be'),
])
def test_outdoor_metrics_arguments(epw, arguments, message):
    with pytest.raises(ValueError, match=message):
        outdoor_metrics(epw, **arguments)


def test_energyplus_running_means_of_a_constant_temperature(tmp_path):
    means = energyplus_running_means(_write_epw(tmp_path / 'constant.epw', [15.0] * 8760))

    assert len(means) == DAYS
    assert means['PMOT'].to_numpy() == pytest.approx(15.0)
    # The running mean of CEN 15251 starts with equation 19.82, which is not divided by 1 - alpha^7, and then tends to
    # the daily mean with equation 19.83
    alpha = ENERGYPLUS_CEN15251_ALPHA
    assert means['RMOT'][0] == pytest.approx(15 * (1 - alpha ** 7))
    assert means['RMOT'][10] == pytest.approx(15 - 15 * alpha ** 7 * alpha ** 10)
    assert means['RMOT'].iloc[-1] == pytest.approx(15.0)


def test_energyplus_daily_means_of_the_simulated_days(tmp_path):
    # The temperature of each hour is the number of the day: the daily mean of a simulated day is that of the first
    # timestep of each hour, interpolated between the previous hourly value and the current one, (n - 1)/n of the
    # difference with the last hour of the previous day in the first hour
    temperatures = np.repeat(np.arange(DAYS, dtype=float), 24)
    for n in (1, 4, 6):
        means = energyplus_running_means(_write_epw(tmp_path / 'days.epw', temperatures), timesteps_per_hour=n,
                                         start_date='10/02')
        assert means['date'][0] == pd.Timestamp('2007-02-10')
        simulated = means['simulated_daily_mean'].to_numpy()
        # On the first day, the hour before the first one is the last hour of the same day
        assert simulated[0] == 40
        assert simulated[1:] == pytest.approx(np.arange(41, DAYS) - (n - 1) / n / 24)
        # Before the run period, the daily means of the weather file
        assert means['PMOT'][0] == pytest.approx(np.mean(np.arange(10, 40)))
        assert means['PMOT'][1] == pytest.approx((np.sum(np.arange(11, 40)) + 40) / 30)
        assert means['PMOT'][2] == pytest.approx((np.sum(np.arange(12, 40)) + 40 + simulated[1]) / 30)


def test_energyplus_running_means_at_the_beginning_of_the_year(tmp_path):
    temperatures = _temperatures()
    mean = temperatures.reshape(DAYS, 24).mean(axis=1)
    means = energyplus_running_means(_write_epw(tmp_path / 'weather.epw', temperatures))

    # The days before 1 January are the last ones of the weather file
    assert means['PMOT'][0] == pytest.approx(mean[-30:].mean())
    alpha = ENERGYPLUS_CEN15251_ALPHA
    assert means['RMOT'][0] == pytest.approx((1 - alpha) * sum(alpha ** (k - 1) * mean[-k] for k in range(1, 8)))
    assert means['RMOT'][1] == pytest.approx(alpha * means['RMOT'][0] + (1 - alpha) * mean[0])


def test_energyplus_running_means_of_a_run_period_from_january(tmp_path):
    # The temperature of each hour is the number of the day (from 0). With a run period that begins between the 2nd and
    # the 30th of January, EnergyPlus 25.1 (ThermalComfort.cc) writes the daily mean of 31 December (364) over that of
    # the day before the run period, which stays in the 30 days of PMOT for 30 days (finding E1-1 of the review of
    # 1.2.0); with one timestep per hour, the daily means of the simulated days are those of the weather file
    path = _write_epw(tmp_path / 'days.epw', np.repeat(np.arange(DAYS, dtype=float), 24))
    means = energyplus_running_means(path, timesteps_per_hour=1, start_date='08/01')
    simulated = means['simulated_daily_mean'].to_numpy()
    assert simulated[:3] == pytest.approx([7, 8, 9])
    # The 29 days before 7 January: from 9 December (342) to 6 January (5)
    before = list(range(DAYS - 23, DAYS)) + list(range(0, 6))
    assert means['PMOT'][0] == pytest.approx((sum(before) + 364) / 30)
    for k in range(1, 30):
        assert means['PMOT'][k] == pytest.approx(np.mean(before[k:] + [364] + list(simulated[:k]))), k
    assert means['PMOT'][30] == pytest.approx(np.mean(simulated[:30]))
    # RMOT has no such step
    alpha = ENERGYPLUS_CEN15251_ALPHA
    assert means['RMOT'][0] == pytest.approx((1 - alpha) * sum(alpha ** (k - 1) * (7 - k) for k in range(1, 8)))
    # Nor PMOT from 1 January (the day before is 31 December) or from the 31st (no day of December)
    for start, first in (('01/01', 0), ('31/01', 30), ('01/03', 59)):
        other = energyplus_running_means(path, timesteps_per_hour=1, start_date=start)
        assert other['PMOT'][0] == pytest.approx(np.mean([(first - k) % DAYS for k in range(1, 31)])), start


def test_energyplus_running_means_after_the_new_year(tmp_path):
    # EnergyPlus 25.1 reads the weather file again from its first day after 31 December, in years of 365 days, and both
    # running means go on (measured on 2026-12-31 with run periods from 20 December to 10 February, to 10 January of the
    # second year after and to 10 March of a leap year, and of two whole years: 2e-14 °C at most). The temperature of
    # each hour is the number of the day (from 0)
    path = _write_epw(tmp_path / 'days.epw', np.repeat(np.arange(DAYS, dtype=float), 24))
    alpha = ENERGYPLUS_CEN15251_ALPHA
    for n in (1, 4):
        until_the_end = energyplus_running_means(path, timesteps_per_hour=n, start_date='20/12')
        means = energyplus_running_means(path, timesteps_per_hour=n, start_date='20/12', number_of_days=80)
        pd.testing.assert_frame_equal(means.iloc[:12], until_the_end)
        # The years, 2008 without 29 February
        dates = means['date'].dt.strftime('%Y-%m-%d').tolist()
        assert dates[11:13] == ['2007-12-31', '2008-01-01'] and dates[70:72] == ['2008-02-28', '2008-03-01']
        assert means['daily_mean'].tolist() == list(range(353, 365)) + list(range(68))
        # The first timestep of 1 January is interpolated from the last hour of 31 December
        simulated = means['simulated_daily_mean'].to_numpy()
        assert simulated[12] == pytest.approx((n - 1) / n * 364 / 24)
        assert simulated[13] == pytest.approx(1 - (n - 1) / n / 24)
        for day in (12, 25, 45, 79):
            previous = [simulated[day - k] if day >= k else 353 + day - k for k in range(1, 31)]
            assert means['PMOT'][day] == pytest.approx(np.mean(previous)), day
            expected = alpha * means['RMOT'][day - 1] + (1 - alpha) * simulated[day - 1]
            assert means['RMOT'][day] == pytest.approx(expected)
    # On the day of the year on which the run period began, a year later, nothing begins again: neither the repeated
    # first day of the warm-up nor the step of the run periods that begin in January
    means = energyplus_running_means(path, timesteps_per_hour=4, start_date='08/01', number_of_days=365 + 40)
    simulated = means['simulated_daily_mean'].to_numpy()
    assert means['date'][365] == pd.Timestamp('2008-01-08')
    assert simulated[0] == 7 and simulated[365] == pytest.approx(7 - 3 / 4 / 24)
    for day in (365, 366, 380):
        assert means['PMOT'][day] == pytest.approx(simulated[day - 30:day].mean())
    # Fewer days than those left in the year
    pd.testing.assert_frame_equal(energyplus_running_means(path, start_date='01/03', number_of_days=3),
                                  energyplus_running_means(path, start_date='01/03').iloc[:3])
    # With a .stat file, the mean of the month of each day
    stat = _write_stat(tmp_path / 'means.stat')
    means = energyplus_running_means(path, start_date='30/12', number_of_days=35, stat_file=stat)
    assert means['PMOT'].tolist() == [STAT_MEANS[11]] * 2 + [STAT_MEANS[0]] * 31 + [STAT_MEANS[1]] * 2


@pytest.mark.parametrize('arguments, message', [
    (dict(timesteps_per_hour=7), 'timesteps_per_hour must be one of'),
    (dict(start_date='31/02'), 'start_date must be'),
    (dict(number_of_days=0), 'number_of_days must be an integer of at least 1, not 0'),
    (dict(number_of_days=2.5), 'number_of_days must be an integer of at least 1, not 2.5'),
    (dict(number_of_days=True), 'number_of_days must be an integer of at least 1, not True'),
])
def test_energyplus_running_means_arguments(epw, arguments, message):
    with pytest.raises(ValueError, match=message):
        energyplus_running_means(epw, **arguments)


def test_energyplus_running_means_need_a_year(tmp_path):
    path = _write_epw(tmp_path / 'weather.epw', _temperatures())
    lines = path.read_text().splitlines()
    path.write_text('\n'.join(lines[:-24]) + '\n')
    with pytest.raises(ValueError, match='365 days'):
        energyplus_running_means(path)


def test_energyplus_running_means_with_29_february(tmp_path):
    # Task E1 of the review of 1.2.0, measured with EnergyPlus 25.1: with a weather file of 366 days whose header does
    # not say that it observes leap years, EnergyPlus simulates a year of 365 days with the records of the dates of the
    # simulated days (29 February left out, whatever the year of the run period), and reads the days before the run
    # period by their position in the file, counting a year of 365 days. The temperature of each hour is the position
    # of its day in the file
    alpha = ENERGYPLUS_CEN15251_ALPHA
    for observed in (None, 'No'):
        path = _write_leap_epw(tmp_path / f'leap_{observed}.epw', observed=observed)
        means = energyplus_running_means(path, timesteps_per_hour=1, start_date='05/03')
        assert len(means) == 365 - 63 and means['date'][0] == pd.Timestamp('2007-03-05')
        # The simulated days by their dates: 5 March is the 65th day of the file (64)
        assert means['daily_mean'].tolist() == list(range(64, 366)) and means['simulated_daily_mean'][0] == 64
        # The 30 days before the run period by their position: from the 34th to the 63rd day of the file (33 to 62),
        # with 29 February (59) and without 4 March (63); then those of the simulation
        assert means['PMOT'][0] == pytest.approx(np.mean(np.arange(33, 63)))
        assert means['PMOT'][1] == pytest.approx((np.sum(np.arange(34, 63)) + 64) / 30)
        assert means['RMOT'][0] == pytest.approx((1 - alpha) * sum(alpha ** (k - 1) * (63 - k) for k in range(1, 8)))
    # From 5 January: the days of January before it and the last ones of the file before its 366th day (30 December,
    # 364, in the place of 31 December, 365), which EnergyPlus also writes over the day before the run period
    # (finding E1-1 of the review of 1.2.0)
    january = energyplus_running_means(path, timesteps_per_hour=1, start_date='05/01')
    assert january['PMOT'][0] == pytest.approx((sum(range(339, 365)) + 0 + 1 + 2 + 364) / 30)
    read = (3, 2, 1, 0, 364, 363, 362)
    assert january['RMOT'][0] == pytest.approx((1 - alpha) * sum(alpha ** k * value for k, value in enumerate(read)))
    # The rows of compute_setpoints are those of the simulated days: 1 March after 28 February
    setpoints = compute_setpoints(path, 1, 2, 3, timesteps_per_hour=1, start_date='28/02')
    assert len(setpoints) == (365 - 58) * 24
    assert setpoints['Tout'][:48].tolist() == [58.0] * 24 + [60.0] * 24
    assert setpoints['datetime'][24] == pd.Timestamp('2007-03-01 01:00')
    # A file of 366 days without 29 February
    lines = path.read_text().splitlines()
    path.write_text('\n'.join(line.replace('2008,2,29,', '2008,2,28,') for line in lines) + '\n')
    with pytest.raises(ValueError, match='has 366 days: .* or of 366 days with 29 February'):
        energyplus_running_means(path)


@pytest.mark.parametrize('days', [365, 366])
def test_the_running_means_of_energyplus_with_a_weather_file_of_leap_years(tmp_path, days):
    # EnergyPlus 25.1 does not simulate the adaptive comfort models of the People objects (whose running means the
    # ACCIS reads) with a weather file whose header says that it observes leap years, whatever its number of days:
    # measured on 2026-11-18, the severe error 'AdaptiveComfort Reporting does not work correctly with leap years in
    # weather files' stops it before the simulation
    if days == 366:
        path = _write_leap_epw(tmp_path / 'leap.epw', observed='Yes')
    else:
        path = _write_epw(tmp_path / 'weather.epw', _temperatures())
        lines = path.read_text().splitlines()
        lines[4] = 'HOLIDAYS/DAYLIGHT SAVINGS, yes,0,0,0'
        path.write_text('\n'.join(lines) + '\n')
    message = r'says that it observes leap years .*EnergyPlus 25\.1 does not simulate the adaptive comfort models'
    with pytest.raises(ValueError, match=message):
        energyplus_running_means(path)
    with pytest.raises(ValueError, match=message):
        compute_setpoints(path, 1, 2, 3)


def test_the_monthly_means_of_a_stat_file(tmp_path):
    # The line 'Daily Avg', 8 lines after the title of the monthly statistics of the dry-bulb temperatures, columns 3 to
    # 14 (separated by tabs), as CalcThermalComfortAdaptiveASH55 of EnergyPlus 25.1 reads them (task E1)
    assert read_stat_monthly_means(_write_stat(tmp_path / 'weather.stat')).tolist() == STAT_MEANS
    if GOLDEN_STAT.exists():
        assert read_stat_monthly_means(GOLDEN_STAT).tolist() == GOLDEN_MEANS
    # Without the title, or without 12 numbers in that line
    path = tmp_path / 'empty.stat'
    path.write_text('', encoding='utf-8')
    with pytest.raises(ValueError, match="has no line 'Monthly Statistics for Dry Bulb temperatures'"):
        read_stat_monthly_means(path)
    lines = (tmp_path / 'weather.stat').read_text(encoding='latin-1').splitlines()
    for wrong in ('\t'.join(lines[10].split('\t')[:-3]), lines[10].replace('12.3', 'a')):
        path.write_text('\n'.join(lines[:10] + [wrong] + lines[11:]) + '\n', encoding='latin-1')
        with pytest.raises(ValueError, match='its line 11, 8 lines after .* has not the daily averages of the 12 '
                                             'months'):
            read_stat_monthly_means(path)
    path.write_text('\n'.join(lines[:5]) + '\n', encoding='latin-1')
    with pytest.raises(ValueError, match='has not the daily averages'):
        read_stat_monthly_means(path)


def test_energyplus_running_means_with_a_stat_file(tmp_path):
    epw = _write_epw(tmp_path / 'weather.epw', _temperatures())
    without = energyplus_running_means(epw)
    assert stat_file_of(epw) is None and without.attrs['stat_file'] is None
    # A .stat file next to the weather file: PMOT is the mean of the month of each day in it, as EnergyPlus takes it
    stat = _write_stat(tmp_path / 'weather.stat')
    means = energyplus_running_means(epw)
    assert stat_file_of(epw) == stat and means.attrs['stat_file'] == str(stat)
    np.testing.assert_array_equal(means['PMOT'], np.array(STAT_MEANS)[means['date'].dt.month - 1])
    # RMOT and the daily means do not use it
    pd.testing.assert_frame_equal(means.drop(columns='PMOT'), without.drop(columns='PMOT'))
    assert not np.allclose(means['PMOT'], without['PMOT'])
    # Without it, or with another .stat file
    pd.testing.assert_frame_equal(energyplus_running_means(epw, stat_file=None), without)
    (tmp_path / 'other').mkdir()
    other = _write_stat(tmp_path / 'other' / 'other.stat', [mean + 1 for mean in STAT_MEANS])
    from_march = energyplus_running_means(epw, start_date='15/03', stat_file=other)
    assert from_march['PMOT'][0] == pytest.approx(STAT_MEANS[2] + 1) and from_march.attrs['stat_file'] == str(other)
    with pytest.raises(FileNotFoundError, match='does not exist'):
        energyplus_running_means(epw, stat_file=tmp_path / 'missing.stat')
    # A .stat file without the monthly means
    stat.write_text('', encoding='utf-8')
    with pytest.raises(ValueError, match='has no line'):
        energyplus_running_means(epw)


def test_compute_setpoints_with_a_stat_file(tmp_path):
    # INT ASHRAE 55 (PMOT): the comfort temperature of the mean of the month in the .stat file
    epw = _write_epw(tmp_path / 'weather.epw', _temperatures())
    without = compute_setpoints(epw, 2, 80, 3)
    stat = _write_stat(tmp_path / 'weather.stat')
    result = compute_setpoints(epw, 2, 80, 3)
    assert result.attrs['stat_file'] == str(stat) and without.attrs['stat_file'] is None
    # The month of the beginning of each hour (the datetime is its end), and the second hour of each day (in the first
    # one, the first timestep reads the running mean of the previous day)
    months = (result['datetime'] - pd.Timedelta(hours=1)).dt.month.to_numpy()
    second_hours = (result['datetime'].dt.hour == 2).to_numpy()
    expected = np.array(STAT_MEANS)[months - 1]
    np.testing.assert_allclose(result['PMOT'], expected)
    np.testing.assert_allclose(result['ComfTemp'][second_hours], (0.31 * expected + 17.8)[second_hours], atol=1e-9)
    assert not np.allclose(result['ComfTemp'][second_hours], without['ComfTemp'][second_hours])
    pd.testing.assert_frame_equal(compute_setpoints(epw, 2, 80, 3, stat_file=None), without)


def test_the_setpoint_programs_are_those_of_the_code():
    programs = get_setpoint_ems_programs(1, 2, 3)
    sections = {}
    name = None
    for line in get_setpoint_ems_code(1, 2, 3).splitlines():
        if line.startswith('! --- '):
            name = line[len('! --- '):].split(':')[0].split(',')[0]
            sections[name] = []
        elif name is not None and line:
            sections[name].append(line.strip())

    assert list(programs) == ['SetInputData_<zone>', 'SetAppLimits', 'ApplyCAT', 'SetComfTemp', 'SetAST',
                              'SetAST_Master', 'SetAST_CS1_0', 'SetAST_CS1_1', 'SetASTnoTol']
    for name in ('SetInputData_<zone>', 'SetAppLimits', 'ApplyCAT', 'SetComfTemp', 'SetAST', 'SetAST_Master',
                 'SetASTnoTol'):
        assert [line.strip() for line in programs[name]] == sections[name], name
    # The subprograms are whole (the code shows the lines of the comfort mode), so SetAST_Master can run them
    assert 'if (ComfMod == 3)' in [line.strip() for line in programs['SetAST_CS1_1']]


@pytest.mark.parametrize('arguments, message', [
    (dict(comfort_standard=1, comfort_mode=3), 'needs a category'),
    (dict(comfort_standard=1, category=2), 'needs a comfort_mode'),
    (dict(comfort_standard=1, category=5, comfort_mode=3), 'is not a category'),
    (dict(comfort_standard=50), 'is not a comfort standard'),
])
def test_the_setpoint_programs_need_the_category_and_comfort_mode(arguments, message):
    with pytest.raises(ValueError, match=message):
        get_setpoint_ems_programs(**arguments)


def test_compute_setpoints_of_en16798(epw):
    result = compute_setpoints(epw, 1, 2, 3, setpoint_tolerance=0.1)
    means = energyplus_running_means(epw)

    assert list(result.columns) == ['datetime', 'Tout', 'RMOT', 'PMOT', 'Tout_metric', 'ComfTemp', 'ACST', 'AHST',
                                    'ACSTnoTol', 'AHSTnoTol', 'applicable', 'cooling_season']
    assert len(result) == 8760 and result.attrs['metric'] == 'RMOT'
    assert result['Tout_metric'].equals(result['RMOT'])
    rmot = np.repeat(means['RMOT'].to_numpy(), 24)
    assert result['RMOT'].to_numpy() == pytest.approx(rmot)
    later = result['datetime'].dt.hour != 1
    # Out of the first hour of each day, the setpoints of the running mean of the day (EN 16798-1, category II: +3 and
    # -4 K, horizontally extended out of 10 to 30 °C)
    expected = 0.33 * np.clip(rmot, 10, 30) + 18.8
    assert result['ComfTemp'][later & (rmot >= 10)].to_numpy() == pytest.approx((0.33 * rmot + 18.8)[later & (rmot >= 10)])
    assert result['ACSTnoTol'][later].to_numpy() == pytest.approx((expected + 3)[later], abs=1e-4)
    assert result['AHSTnoTol'][later].to_numpy() == pytest.approx((expected - 4)[later], abs=1e-4)
    assert result['ACST'][later].to_numpy() == pytest.approx((expected + 3 - 0.1)[later], abs=1e-4)
    applicable = (rmot >= 10) & (rmot <= 30)
    assert (result['applicable'][later].to_numpy() == applicable[later]).all()
    # In the first hour of each day (but the first one), the first timestep has the running mean of the previous day
    previous = np.roll(np.repeat(means['RMOT'].to_numpy(), 24), 24)
    first_hours = ~later.to_numpy()
    comfort = (0.33 * previous + 18.8) / 6 + (0.33 * rmot + 18.8) * 5 / 6
    assert result['ComfTemp'][first_hours].to_numpy()[1:] == pytest.approx(comfort[first_hours][1:])
    # The cooling season, from 1 May to 30 September
    season = result.groupby(result['datetime'].dt.date)['cooling_season'].last()
    assert season[pd.Timestamp('2007-04-30').date()] == 0 and season[pd.Timestamp('2007-05-01').date()] == 1
    assert season[pd.Timestamp('2007-09-30').date()] == 1 and season[pd.Timestamp('2007-10-01').date()] == 0


def test_compute_setpoints_of_esp_cte_follow_the_time(epw):
    # CurrentTime is the time at the end of the timestep: the timestep that ends at 8:00 has the setpoints of the day.
    # The ROUNDING lines of the EMS lower a cooling setpoint that is already a multiple of 1/SetpointAcc by one step
    # (27 is 26.9999 with SetpointAcc 10000), and keep such a heating setpoint
    result = compute_setpoints(epw, 0, frequency='timestep', setpoint_tolerance=0)
    steps = result.set_index('datetime')
    assert steps.loc['2007-01-03 07:50', 'ACST'] == pytest.approx(26.9999)
    assert steps.loc['2007-01-03 08:00', 'ACST'] == pytest.approx(24.9999)
    assert steps.loc['2007-01-03 07:50', 'AHST'] == 17 and steps.loc['2007-01-03 08:00', 'AHST'] == 20
    assert steps.loc['2007-01-03 07:50', 'ACSTnoTol'] == 27
    assert result.attrs['metric'] is None and result['Tout_metric'].isna().all()
    # Static setpoints: no comfort temperature
    assert result['ComfTemp'].isna().all()
    hourly = compute_setpoints(epw, 0, setpoint_tolerance=0).set_index('datetime')
    assert hourly.loc['2007-01-03 08:00', 'ACST'] == pytest.approx((5 * 26.9999 + 24.9999) / 6)


def test_compute_setpoints_timesteps(epw):
    result = compute_setpoints(epw, 2, 80, 3, timesteps_per_hour=4, frequency='timestep', start_date='20/12')

    assert len(result) == 12 * 24 * 4
    assert result['datetime'].iloc[0] == pd.Timestamp('2007-12-20 00:15')
    assert result['datetime'].iloc[-1] == pd.Timestamp('2008-01-01 00:00')
    # The outdoor temperature of each timestep, interpolated; on the first day, from the last hour of the same day
    temperatures = _temperatures().reshape(DAYS, 24)
    first = temperatures[353]
    assert result['Tout'].iloc[3] == pytest.approx(first[0])
    assert result['Tout'].iloc[0] == pytest.approx(first[23] + (first[0] - first[23]) / 4)
    assert result['Tout'].iloc[5] == pytest.approx(first[0] + 2 * (first[1] - first[0]) / 4)
    # The running mean of the first timestep of the run period is 0 (EnergyPlus has not calculated it yet)
    assert result['ComfTemp'].iloc[0] == pytest.approx(17.8)
    assert result['ComfTemp'].iloc[1] == pytest.approx(0.31 * result['PMOT'].iloc[1] + 17.8)


def test_compute_setpoints_with_the_setpoints_of_a_hook(epw):
    # The setpoints that a hook of the backend of the API gave to a zone in each timestep (accim 1.2.0): the program
    # ApplyHookSetpoints_<zone> gives them to the ACCIS, as in the models prepared for a hook
    arguments = dict(setpoint_tolerance=0.1, frequency='timestep', start_date='15/07')
    plain = compute_setpoints(epw, 1, 2, 3, **arguments)
    steps = 2 * 24 * 6
    heating = 21 + 0.00123 * np.arange(steps)
    cooling = 25.5 + 0.00123 * np.arange(steps)
    pairs = [(float(low), float(high)) for low, high in zip(heating, cooling)]
    # No setpoints in two timesteps (None, and NaN), and none after the second day
    pairs[5], pairs[7] = None, (np.nan, np.nan)

    hooked = compute_setpoints(epw, 1, 2, 3, hook_setpoints=pairs, **arguments)

    assert list(hooked.columns) == list(plain.columns) and len(hooked) == len(plain)
    given = np.arange(len(plain)) < steps
    given[[5, 7]] = False
    # Without a pair, the setpoints of the comfort standard, as without the hook
    pd.testing.assert_frame_equal(hooked[~given], plain[~given])
    of_hook = np.delete(np.arange(steps), [5, 7])
    # With it, those of the hook: with the tolerance of the setpoints of the zone and their rounding (a ten-thousandth)
    assert hooked['AHSTnoTol'][given].to_numpy() == pytest.approx(heating[of_hook], abs=1e-9)
    assert hooked['ACSTnoTol'][given].to_numpy() == pytest.approx(cooling[of_hook], abs=1e-9)
    assert hooked['AHST'][given].to_numpy() == pytest.approx(heating[of_hook] + 0.1, abs=1.01e-4)
    assert hooked['ACST'][given].to_numpy() == pytest.approx(cooling[of_hook] - 0.1, abs=1.01e-4)
    assert not np.allclose(hooked['ACST'][given], plain['ACST'][given], atol=0.01)
    # The comfort temperature, the applicability and the outdoor temperatures stay those of the comfort standard
    for column in ('Tout', 'RMOT', 'PMOT', 'ComfTemp', 'applicable', 'cooling_season'):
        assert hooked[column].equals(plain[column]), column
    # The minimum and maximum of the setpoints of the zone bound those of the hook too
    limited = compute_setpoints(epw, 1, 2, 3, hook_setpoints=pairs, heating_setpoint_minimum=21.2,
                                cooling_setpoint_maximum=25.6, **arguments)
    assert limited['AHSTnoTol'][given].to_numpy() == pytest.approx(np.maximum(heating[of_hook], 21.2), abs=1e-9)
    assert limited['ACSTnoTol'][given].to_numpy() == pytest.approx(np.minimum(cooling[of_hook], 25.6), abs=1e-9)
    assert limited['AHST'][given].to_numpy() == pytest.approx(np.maximum(heating[of_hook], 21.2) + 0.1, abs=1.01e-4)
    assert limited['ACST'][given].to_numpy() == pytest.approx(np.minimum(cooling[of_hook], 25.6) - 0.1, abs=1.01e-4)
    # The hourly values are the means of those of the timesteps
    hourly = compute_setpoints(epw, 1, 2, 3, hook_setpoints=pairs, setpoint_tolerance=0.1, start_date='15/07')
    assert hourly['ACSTnoTol'].iloc[1] == pytest.approx(cooling[6:12][[0, 2, 3, 4, 5]].sum() / 6
                                                        + plain['ACSTnoTol'].iloc[7] / 6)
    # An empty list is no setpoints of the hook
    pd.testing.assert_frame_equal(compute_setpoints(epw, 1, 2, 3, hook_setpoints=[], **arguments), plain)


def test_compute_setpoints_after_the_new_year(epw):
    # A run period that goes over the new year (number_of_days): the setpoints of its first year are those of the calls
    # without it, and then the running means go on with the days of January of the weather file
    arguments = dict(timesteps_per_hour=2, start_date='29/12', frequency='timestep')
    result = compute_setpoints(epw, 1, 2, 3, number_of_days=10, **arguments)
    first_year = compute_setpoints(epw, 1, 2, 3, **arguments)
    assert len(first_year) == 3 * 48 and len(result) == 10 * 48
    pd.testing.assert_frame_equal(result.iloc[:len(first_year)], first_year)
    assert result['datetime'].iloc[[143, 144, 479]].tolist() == [
        pd.Timestamp('2008-01-01 00:00'), pd.Timestamp('2008-01-01 00:30'), pd.Timestamp('2008-01-08 00:00')]
    temperatures = read_epw_dry_bulb(epw)['dry_bulb'].to_numpy()
    assert result['Tout'].iloc[143:149].tolist() == pytest.approx(
        [temperatures[-1], (temperatures[-1] + temperatures[0]) / 2, temperatures[0],
         (temperatures[0] + temperatures[1]) / 2, temperatures[1], (temperatures[1] + temperatures[2]) / 2])
    means = energyplus_running_means(epw, 2, '29/12', number_of_days=10)
    assert result['RMOT'].tolist() == np.repeat(means['RMOT'], 48).tolist()
    # The EMS reads the running mean of the previous day in the first timestep of each day, also on 1 January
    read = np.r_[0, result['RMOT'].to_numpy()[:-1]]
    applicable = (read >= 10) & (read <= 30)
    assert result['ComfTemp'].to_numpy()[applicable] == pytest.approx(0.33 * read[applicable] + 18.8)
    # The outdoor metrics that the EMS calculates: the mean of the 7 previous days, that of the month (which changes on
    # 1 January) and T0 of the Dutch ATG (the day itself)
    custom = dict(custom_slope=0.31, custom_intercept=17.8, custom_cooling_offset=3.5, custom_heating_offset=-3.5,
                  custom_cooling_upper_limit=33.5, custom_heating_upper_limit=33.5)
    daily = temperatures.reshape(-1, 24)
    order = np.r_[np.arange(DAYS - 40, DAYS), np.arange(7)]
    mean, middle = daily.mean(axis=1)[order], ((daily.max(axis=1) + daily.min(axis=1)) / 2)[order]
    first = 40 - 3
    metrics = {name: compute_setpoints(epw, 99, None, 3, number_of_days=10, custom_outdoor_metric=name, custom_days=7,
                                       **custom, **arguments)['Tout_metric'].to_numpy().reshape(10, 48)
               for name in ('ndrm', 'monthly_mean', 'te_ref_nl')}
    for day in range(10):
        today = first + day
        assert metrics['ndrm'][day] == pytest.approx(mean[today - 7:today].mean())
        assert metrics['te_ref_nl'][day] == pytest.approx(
            (middle[today] + 0.8 * middle[today - 1] + 0.4 * middle[today - 2] + 0.2 * middle[today - 3]) / 2.4)
    december, january = temperatures[-31 * 24:].mean(), temperatures[:31 * 24].mean()
    assert metrics['monthly_mean'][:, 0] == pytest.approx([december] * 3 + [january] * 7)
    # The day of the year begins again: a cooling season from 1 November (305) to 4 January, by its first day of the
    # year and the day after its last one
    season = compute_setpoints(epw, 2, 80, 3, number_of_days=10, cooling_season_start=305, cooling_season_end=5,
                               **arguments)['cooling_season'].to_numpy().reshape(10, 48)
    assert season[:, 5].tolist() == [1] * 7 + [0] * 3


def test_compute_setpoints_of_a_run_period_changed_after_the_weather_file(epw):
    # The programs of the outdoor metric of an output IDF have the values of the weather file of the first day of the
    # RunPeriod that it had when AddAccis wrote them; in a run period that begins on another day, the outdoor metric
    # begins with PMOT (accim.sim.ems.outdoor_metric): outdoor_metric_start is that first day
    custom = dict(custom_slope=0.31, custom_intercept=17.8, custom_cooling_offset=3.5, custom_heating_offset=-3.5,
                  custom_cooling_upper_limit=33.5, custom_heating_upper_limit=33.5, custom_outdoor_metric='ndrm',
                  custom_days=7)
    arguments = dict(start_date='01/03', number_of_days=9, frequency='timestep', timesteps_per_hour=2)

    def metric(comfort_standard=99, more=custom, **start):
        return compute_setpoints(epw, comfort_standard, 80, 3, **more, **arguments, **start)['Tout_metric']

    # The same day: the values of the weather file
    for start in ('01/03', 60):
        pd.testing.assert_series_equal(metric(outdoor_metric_start=start), metric())
    changed = metric(outdoor_metric_start='01/01')
    pd.testing.assert_series_equal(changed, metric(outdoor_metric_start='pmot'))
    assert np.abs(changed - metric())[2:48 * 6].min() > 0.05
    # JPN Rijal: the running mean that the EMS calculates (with the weather file, comfort standard 3 does not read the
    # RMOT of EnergyPlus) begins with PMOT too
    pmot = energyplus_running_means(epw, 2, '01/03')['PMOT'][0]
    assert metric(3, {}, outdoor_metric_start='01/01')[1:48].tolist() == pytest.approx([pmot] * 47)
    with pytest.raises(ValueError, match="outdoor_metric_start must be 'epw' or 'pmot', or a day"):
        metric(outdoor_metric_start='31/02')


@pytest.mark.parametrize('pairs, message', [
    ([21.0, 25.0, 26.0], 'hook_setpoints must have a pair'),
    ([(21.0, 25.0, 26.0)], 'hook_setpoints must have a pair'),
    ([(21.0, 25.0)] * (24 * 6 + 1), 'hook_setpoints has 145 pairs, more than the 144 timesteps'),
])
def test_wrong_setpoints_of_a_hook_for_compute_setpoints(epw, pairs, message):
    with pytest.raises(ValueError, match=message):
        compute_setpoints(epw, 1, 2, 3, hook_setpoints=pairs, start_date='31/12')
    if 'more than' in message:
        # They can be those of the next year too
        compute_setpoints(epw, 1, 2, 3, hook_setpoints=pairs, start_date='31/12', number_of_days=2)
        with pytest.raises(ValueError, match='145 pairs, more than the 144 timesteps of the 1 days from start_date'):
            compute_setpoints(epw, 1, 2, 3, hook_setpoints=pairs, start_date='31/12', number_of_days=1)


@pytest.mark.parametrize('arguments, message', [
    (dict(frequency='daily'), 'frequency must be'),
    (dict(timesteps_per_hour=8), 'timesteps_per_hour must be one of'),
    (dict(setpoint_tolerance=0.1, unknown=1), 'unexpected keyword argument'),
])
def test_compute_setpoints_arguments(epw, arguments, message):
    with pytest.raises((ValueError, TypeError), match=message):
        compute_setpoints(epw, 1, 2, 3, **arguments)


def test_plot_setpoints(epw):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    ax = plot_setpoints(compute_setpoints(epw, 1, 2, 3).iloc[:24 * 30])
    labels = [line.get_label() for line in ax.get_lines()]
    assert labels == ['Cooling setpoint (ACST)', 'Heating setpoint (AHST)', 'Comfort temperature',
                      'Running mean outdoor temperature (RMOT)']
    plt.close(ax.figure)


def _energyplus():
    folder = find_energyplus('25.1', required=False)
    return folder if folder is not None and SAMPLE_IDF.exists() and EPW.exists() else None


def _model(tmp_path, monkeypatch, begin, end, frequency, zone_arguments, year=None, accis_epw=None, **arguments):
    """An output IDF of AddAccis of the sample model whose input IDF has a run period (``year``: its Begin Year and End
    Year, 2002 by default, those of the sample model), with whose first day the programs of the outdoor metric of the
    custom model begin (``accis_epw``: the argument ``epw`` of AddAccis)."""
    from accim.sim.accis import AddAccis, load_idf

    shutil.copy(SAMPLE_IDF, tmp_path / 'TestModel.idf')
    model = load_idf(tmp_path / 'TestModel.idf')
    run_period = model.idfobjects['RunPeriod'][0]
    run_period.Begin_Month, run_period.Begin_Day_of_Month = begin
    run_period.End_Month, run_period.End_Day_of_Month = end
    if year is not None:
        run_period.Begin_Year = run_period.End_Year = year
    model.save()
    monkeypatch.chdir(tmp_path)
    if accis_epw is not None:
        arguments['epw'] = str(accis_epw)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        AddAccis(script_type='vrf_ac', supply_air_temp_input_method='temperature difference', output_type='standard',
                 output_frequencies=[frequency], keep_existing_outputs=False, energyplus_version='auto',
                 setpoint_type='temperature', confirm=True, verbose=False, zone_arguments=zone_arguments, **arguments)
    output_idf = sorted(tmp_path.glob('TestModel[[]*.idf'))[0]
    shutil.copy(output_idf, tmp_path / 'model.idf')
    return tmp_path / 'model.idf'


def _run(model, epw):
    """Simulate a model with EnergyPlus 25.1 in the folder 'out' next to it."""
    energyplus = _energyplus() / 'energyplus.exe'
    return subprocess.run([str(energyplus), '-d', str(model.parent / 'out'), '-p', 'run', '-s', 'C', '-r', '-x', '-w',
                           str(epw), str(model)], capture_output=True, text=True)


def _simulate(tmp_path, monkeypatch, begin, end, frequency, zone_arguments, epw=EPW, **arguments):
    """An output IDF of AddAccis of the sample model simulated with EnergyPlus 25.1 for a run period: its CSV file (the
    other arguments are those of :func:`_model`)."""
    result = _run(_model(tmp_path, monkeypatch, begin, end, frequency, zone_arguments, **arguments), epw)
    assert result.returncode == 0, result.stdout[-3000:]
    return pd.read_csv(tmp_path / 'out' / 'run.csv')


def _leap_epw(path, observed='No'):
    """The weather file of the EnergyPlus tests with 29 February (366 days): the hours of 28 February 10 K warmer, so
    that the days that EnergyPlus reads by their position in the file are not those of their dates; LeapYear Observed
    of its header is ``observed``."""
    lines = EPW.read_text(encoding='latin-1').splitlines()
    header, records = lines[:8], lines[8:]
    assert header[4].startswith('HOLIDAYS/DAYLIGHT SAVINGS')
    header[4] = f'HOLIDAYS/DAYLIGHT SAVINGS,{observed},0,0,0'
    february = [index for index, line in enumerate(records) if line.split(',')[1:3] == ['2', '28']]
    leap_day = []
    for index in february:
        fields = records[index].split(',')
        fields[2], fields[6] = '29', f'{float(fields[6]) + 10:.1f}'
        leap_day.append(','.join(fields))
    end = february[-1] + 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('\n'.join(header + records[:end] + leap_day + records[end:]) + '\n', encoding='latin-1')
    return path


def _compare(results, zone, preview, tolerance):
    """The EMS outputs of a zone against compute_setpoints."""
    def column(text):
        [name] = [c for c in results.columns if c.startswith(f'EMS:{text}_{zone} [')]
        return results[name].to_numpy()

    preview = preview.iloc[:len(results)]
    # Null (the comfort temperature of static setpoints) is reported as 0
    for ours, theirs in (('ComfTemp', 'Comfort Temperature'), ('ACST', 'Adaptive Cooling Setpoint Temperature'),
                         ('AHST', 'Adaptive Heating Setpoint Temperature'),
                         ('ACSTnoTol', 'Adaptive Cooling Setpoint Temperature_No Tolerance'),
                         ('AHSTnoTol', 'Adaptive Heating Setpoint Temperature_No Tolerance')):
        np.testing.assert_allclose(np.nan_to_num(preview[ours].to_numpy()), column(theirs), rtol=0, atol=tolerance,
                                   err_msg=f'{zone} {ours}')


def _running_means(results):
    [cen] = [c for c in results.columns if 'CEN 15251 Adaptive Model Running Average' in c and 'ZONE1' in c]
    [ashrae] = [c for c in results.columns if 'ASHRAE 55 Adaptive Model Running Average' in c and 'ZONE1' in c]
    return results[cen].to_numpy(), results[ashrae].to_numpy()


@pytest.mark.skipif(_energyplus() is None, reason='needs EnergyPlus 25.1 and the sample files of the repository')
def test_compute_setpoints_as_energyplus_from_the_beginning_of_the_year(tmp_path, monkeypatch):
    # INT EN16798-1 (RMOT) in zone 1 and INT ASHRAE 55 (PMOT) in zone 2, 36 days of January and February: the running
    # mean of ASHRAE 55 has the days of the weather file at the beginning and then those of the simulation
    results = _simulate(tmp_path, monkeypatch, (1, 1), (2, 5), 'hourly',
                        {'Block1:Zone2': {'comfort_standard': 2, 'category': 80, 'comfort_mode': 3}},
                        comfort_standard=[1], category=[2], comfort_mode=[3])
    en16798 = compute_setpoints(EPW, 1, 2, 3)
    ashrae = compute_setpoints(EPW, 2, 80, 3)

    assert len(results) == 36 * 24
    # The accuracy of the setpoints: SetpointAcc of AddAccis (10000 by default)
    _compare(results, 'Block1_Zone1', en16798, 1e-4)
    _compare(results, 'Block1_Zone2', ashrae, 1e-4)
    cen, ashrae_mean = _running_means(results)
    np.testing.assert_allclose(en16798['RMOT'][:len(results)], cen, atol=1e-9)
    np.testing.assert_allclose(en16798['PMOT'][:len(results)], ashrae_mean, atol=1e-9)


@pytest.mark.skipif(_energyplus() is None, reason='needs EnergyPlus 25.1 and the sample files of the repository')
def test_compute_setpoints_as_energyplus_in_timesteps_from_july(tmp_path, monkeypatch):
    # The custom model (PMOT) in zone 1 and ESP CTE (static setpoints by the time of the day) in zone 2, 4 days of July
    # in timesteps
    custom = dict(custom_slope=0.31, custom_intercept=17.8, custom_cooling_offset=3.5, custom_heating_offset=-3.5,
                  custom_cooling_upper_limit=33.5, custom_cooling_lower_limit=10, custom_heating_upper_limit=33.5,
                  custom_heating_lower_limit=10)
    results = _simulate(tmp_path, monkeypatch, (7, 1), (7, 4), 'timestep', {'Block1:Zone2': {'comfort_standard': 0}},
                        comfort_standard=[99], category=[1], comfort_mode=[3], **custom)
    preview_custom = compute_setpoints(EPW, 99, None, 3, start_date='01/07', frequency='timestep', **custom)
    preview_cte = compute_setpoints(EPW, 0, start_date='01/07', frequency='timestep')

    assert len(results) == 4 * 24 * 6
    _compare(results, 'Block1_Zone1', preview_custom, 1e-4)
    _compare(results, 'Block1_Zone2', preview_cte, 1e-4)
    cen, ashrae_mean = _running_means(results)
    np.testing.assert_allclose(preview_custom['RMOT'][:len(results)], cen, atol=1e-9)
    np.testing.assert_allclose(preview_custom['PMOT'][:len(results)], ashrae_mean, atol=1e-9)


@pytest.mark.skipif(_energyplus() is None, reason='needs EnergyPlus 25.1 and the sample files of the repository')
def test_compute_setpoints_as_energyplus_from_the_8th_of_january(tmp_path, monkeypatch):
    # INT EN16798-1 (RMOT) in zone 1 and INT ASHRAE 55 (PMOT) in zone 2, from 8 January to 20 February (44 days,
    # hourly): EnergyPlus 25.1 takes the mean of 31 December in place of that of 7 January in the running mean of ASHRAE
    # 55 for 30 days (finding E1-1 of the review of 1.2.0), which was 0.14 °C above it before
    results = _simulate(tmp_path, monkeypatch, (1, 8), (2, 20), 'hourly',
                        {'Block1:Zone2': {'comfort_standard': 2, 'category': 80, 'comfort_mode': 3}},
                        comfort_standard=[1], category=[2], comfort_mode=[3])
    en16798 = compute_setpoints(EPW, 1, 2, 3, start_date='08/01')
    ashrae = compute_setpoints(EPW, 2, 80, 3, start_date='08/01')

    assert len(results) == 44 * 24
    _compare(results, 'Block1_Zone1', en16798, 1e-4)
    _compare(results, 'Block1_Zone2', ashrae, 1e-4)
    cen, ashrae_mean = _running_means(results)
    np.testing.assert_allclose(en16798['RMOT'][:len(results)], cen, atol=1e-9)
    np.testing.assert_allclose(en16798['PMOT'][:len(results)], ashrae_mean, atol=1e-9)
    daily = energyplus_running_means(EPW, 6, '08/01')['PMOT']
    assert ashrae_mean[0] == pytest.approx(daily[0]) and ashrae_mean[0] == pytest.approx(10.574306, abs=1e-6)


@pytest.mark.skipif(_energyplus() is None, reason='needs EnergyPlus 25.1 and the sample files of the repository')
def test_compute_setpoints_as_energyplus_with_a_stat_file(tmp_path, monkeypatch):
    # Task E1 of the review of 1.2.0: with a .stat file next to the weather file, EnergyPlus takes as the running mean
    # of ASHRAE 55 of each day the mean of its month in the .stat file. INT EN16798-1 (RMOT) in zone 1 and INT ASHRAE 55
    # (PMOT) in zone 2, from 20 January to 10 February (22 days, hourly)
    weather = tmp_path / 'weather'
    weather.mkdir()
    epw = Path(shutil.copy(EPW, weather / 'Seville.epw'))
    stat = _write_stat(weather / 'Seville.stat')
    results = _simulate(tmp_path, monkeypatch, (1, 20), (2, 10), 'hourly',
                        {'Block1:Zone2': {'comfort_standard': 2, 'category': 80, 'comfort_mode': 3}},
                        epw=epw, comfort_standard=[1], category=[2], comfort_mode=[3])
    en16798 = compute_setpoints(epw, 1, 2, 3, start_date='20/01')
    ashrae = compute_setpoints(epw, 2, 80, 3, start_date='20/01')

    assert len(results) == 22 * 24 and ashrae.attrs['stat_file'] == str(stat)
    cen, ashrae_mean = _running_means(results)
    np.testing.assert_allclose(ashrae_mean, np.repeat([STAT_MEANS[0]] * 12 + [STAT_MEANS[1]] * 10, 24), atol=1e-9)
    np.testing.assert_allclose(en16798['RMOT'][:len(results)], cen, atol=1e-9)
    _compare(results, 'Block1_Zone1', en16798, 1e-4)
    _compare(results, 'Block1_Zone2', ashrae, 1e-4)
    # Those of the weather file alone (without the .stat file) are not the setpoints of the simulation
    alone = compute_setpoints(epw, 2, 80, 3, start_date='20/01', stat_file=None)
    assert np.abs(alone['PMOT'][:len(results)].to_numpy() - ashrae_mean).min() > 1
    with pytest.raises(AssertionError):
        _compare(results, 'Block1_Zone2', alone, 1e-4)


@pytest.mark.skipif(_energyplus() is None, reason='needs EnergyPlus 25.1 and the sample files of the repository')
@pytest.mark.parametrize('begin, end, year', [((3, 5), (3, 15), None), ((3, 5), (3, 15), 2024),
                                              ((1, 5), (3, 10), None)])
def test_compute_setpoints_as_energyplus_with_29_february(tmp_path, monkeypatch, begin, end, year):
    # Task E1 of the review of 1.2.0: a weather file of 366 days (that of Seville with 29 February) whose header does
    # not say that it observes leap years. EnergyPlus 25.1 simulates the days by their dates without 29 February, in
    # 2002 (the year of the run period of the sample model) and in 2024, a leap year; from 5 March, the days before the
    # run period are those of the 30 (and 7) positions before the 64th of the file, with 29 February and without 4
    # March; from 5 January, those of January and those of the end of the file before its 366th day
    leap = _leap_epw(tmp_path / 'weather' / 'SevilleLeap.epw')
    results = _simulate(tmp_path, monkeypatch, begin, end, 'hourly',
                        {'Block1:Zone2': {'comfort_standard': 2, 'category': 80, 'comfort_mode': 3}}, epw=leap,
                        year=year, comfort_standard=[1], category=[2], comfort_mode=[3])
    start = f'{begin[1]:02d}/{begin[0]:02d}'
    en16798 = compute_setpoints(leap, 1, 2, 3, start_date=start)
    ashrae = compute_setpoints(leap, 2, 80, 3, start_date=start)

    days = (pd.Timestamp(f'2007-{end[0]:02d}-{end[1]:02d}') - pd.Timestamp(f'2007-{begin[0]:02d}-{begin[1]:02d}')).days
    assert len(results) == (days + 1) * 24 and not results['Date/Time'].str.strip().str.startswith('02/29').any()
    _compare(results, 'Block1_Zone1', en16798, 1e-4)
    _compare(results, 'Block1_Zone2', ashrae, 1e-4)
    cen, ashrae_mean = _running_means(results)
    np.testing.assert_allclose(en16798['RMOT'][:len(results)], cen, atol=1e-9)
    np.testing.assert_allclose(en16798['PMOT'][:len(results)], ashrae_mean, atol=1e-9)
    if begin == (3, 5):
        # The days of 29 February (10 K warmer than 28 February) and 4 March: PMOT is not that of the dates
        by_date = energyplus_running_means(EPW, 6, start)['PMOT'][0]
        assert abs(ashrae_mean[0] - by_date) > 0.1


@pytest.mark.skipif(_energyplus() is None, reason='needs EnergyPlus 25.1 and the sample files of the repository')
def test_te_ref_nl_as_energyplus_with_29_february(tmp_path, monkeypatch):
    # The custom model with te_ref_nl and the weather file of 366 days of the previous test, from 25 February to 10
    # March in timesteps: EnergyPlus 25.1 reads T0 from the Schedule:File object of 8784 hours by the dates of the
    # simulated days, without 29 February
    leap = _leap_epw(tmp_path / 'weather' / 'SevilleLeap.epw')
    custom = dict(custom_slope=0.33, custom_intercept=18.8, custom_cooling_offset=2, custom_heating_offset=-3,
                  custom_cooling_upper_limit=30, custom_cooling_lower_limit=10, custom_heating_upper_limit=30,
                  custom_heating_lower_limit=10, custom_outdoor_metric='te_ref_nl')
    results = _simulate(tmp_path, monkeypatch, (2, 25), (3, 10), 'timestep', None, epw=leap, accis_epw=leap,
                        comfort_standard=[99], category=[1], comfort_mode=[3], **custom)
    preview = compute_setpoints(leap, 99, None, 3, start_date='25/02', frequency='timestep', **custom)

    assert len(results) == 14 * 24 * 6
    _compare(results, 'Block1_Zone1', preview, 1e-4)
    [column] = [c for c in results.columns if c.startswith('EMS:Tout_metric_Block1_Zone1 [')]
    np.testing.assert_allclose(preview['Tout_metric'][:len(results)], results[column], atol=1e-9)


@pytest.mark.skipif(_energyplus() is None, reason='needs EnergyPlus 25.1 and the sample files of the repository')
def test_energyplus_does_not_simulate_the_accis_with_a_weather_file_of_leap_years(tmp_path, monkeypatch):
    # With LeapYear Observed 'Yes' in the header of the weather file, EnergyPlus 25.1 stops before the simulation of a
    # model with the adaptive comfort models of the People objects, which the ACCIS reads; and so it does with a file
    # of 365 days with that header. compute_setpoints raises a ValueError with them
    model = _model(tmp_path, monkeypatch, (3, 5), (3, 15), 'hourly', None, comfort_standard=[1], category=[2],
                   comfort_mode=[3])
    weather = tmp_path / 'weather'
    leap = _leap_epw(weather / 'SevilleLeap.epw', observed='Yes')
    lines = EPW.read_text(encoding='latin-1').splitlines()
    lines[4] = 'HOLIDAYS/DAYLIGHT SAVINGS,Yes,0,0,0'
    year = weather / 'SevilleYes.epw'
    year.write_text('\n'.join(lines) + '\n', encoding='latin-1')
    for epw in (leap, year):
        result = _run(model, epw)
        assert result.returncode != 0
        errors = (tmp_path / 'out' / 'run.err').read_text(errors='replace')
        assert 'AdaptiveComfort Reporting does not work correctly with leap years in weather files' in errors
        assert 'Program exited before simulations began' in errors
        with pytest.raises(ValueError, match='says that it observes leap years'):
            compute_setpoints(epw, 1, 2, 3, start_date='05/03')
