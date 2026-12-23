"""Tests for accim.data.postprocessing.main.Table.time_plot with pandas 3.

Before, time_plot read the first date with Series[0], which pandas 3 takes as a label (KeyError: 0),
and built the dates with the frequency aliases 'H' and 'M', which pandas 3 no longer accepts.
The test uses the first 48 hours of two of the CSVs of the sample notebook of Table.
"""
import builtins
import shutil
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import pandas as pd
import pytest
from matplotlib.dates import num2date

from accim.data.postprocessing.main import Table

TABLE_DIR = Path(__file__).resolve().parents[2] / 'accim' / 'sample_files' / 'jupyter_notebooks' / 'Table'
MODEL = 'TestModel[CS_INT EN16798[CA_1[CM_0[HM_2[VC_0[VO_0[MT_50[MW_50[AT_0.1[NS_X'
HOURS = 48

pytestmark = pytest.mark.skipif(not TABLE_DIR.is_dir(), reason='needs the sample files of the repository')


def drawn(axis):
    """The dates and the values of the first line of a subplot."""
    line = axis.lines[0]
    return ([pd.Timestamp(date).round('s').tz_localize(None) for date in num2date(line.get_xdata(orig=False))],
            [float(value) for value in line.get_ydata(orig=False)])


@pytest.fixture
def hourly_table(tmp_path, monkeypatch):
    shutil.copy(TABLE_DIR / 'TestModel.idf', tmp_path)
    for city in ['Aberdeen', 'London']:
        csv_name = f'{MODEL}[United-Kingdom_{city}_Present.csv'
        lines = (TABLE_DIR / csv_name).read_bytes().splitlines(keepends=True)
        (tmp_path / csv_name).write_bytes(b''.join(lines[:HOURS + 1]))
    monkeypatch.chdir(tmp_path)
    return Table(
        source_frequency='hourly',
        frequency='hourly',
        frequency_agg_func='sum',
        standard_outputs=True,
        level=['building'],
        level_agg_func=['mean'],
        level_excluded_zones=[],
        split_epw_names=True,
        idf_path='TestModel.idf',
    )


def test_time_plot_builds_hourly_dates(hourly_table, tmp_path, monkeypatch):
    # Answer 'n' to the questions about renaming the rows and columns of subplots.
    monkeypatch.setattr(builtins, 'input', lambda prompt='': 'n')
    temperature = next(c for c in hourly_table.df.columns
                       if c.startswith('Building_Total_Zone Operative Temperature'))

    figure = hourly_table.time_plot(
        vars_to_gather_rows=['EPW'],
        vars_to_gather_cols=['ComfMod'],
        data_on_y_main_axis=[['Temperature', [temperature]]],
        colorlist_y_main_axis=[['Temperature', ['g']]],
        figname='time_plot_test',
        figsize=2,
        dpi=50,
        confirm_graph=True,
    )

    # Each subplot draws the values of its city, each one at the end of its hour
    for axis, city in zip(figure.axes, ('Aberdeen', 'London')):
        dates, values = drawn(axis)
        assert dates == [pd.Timestamp(1900, 1, 1) + pd.Timedelta(hours=hour) for hour in range(1, HOURS + 1)]
        rows = hourly_table.df[hourly_table.df['EPW'].str.contains(city)]
        assert values == rows[temperature].tolist()
    assert (tmp_path / 'time_plot_test.png').exists()


# The order and the dates of the rows -----------------------------------------------------------------------------

def _plotted(frequency, stamps, **parts):
    """What time_plot draws of a table with these texts and parts of the dates, whose values are 0, 1, 2..."""
    rows = len(stamps)
    table = object.__new__(Table)
    table.frequency = frequency
    names = ['Model', 'ComfStand', 'CAT', 'ComfMod', 'HVACmode', 'VentCtrl', 'VSToffset', 'MinOToffset',
             'MaxWindSpeed', 'ASTtol', 'NameSuffix', 'EPW', 'Source']
    table.df = pd.DataFrame({**{name: [name] * rows for name in names}, 'Date/time': stamps, **parts,
                             'Temperature (°C)': [float(n) for n in range(rows)]})
    table.available_vars_to_gather = names
    figure = table.time_plot(vars_to_gather_rows=['Model'], vars_to_gather_cols=['ComfMod'],
                             data_on_y_main_axis=[['Temperature', ['Temperature (°C)']]],
                             colorlist_y_main_axis=[['Temperature', ['g']]], figsize=2, dpi=40, show=False)
    return drawn(figure.axes[0])


@pytest.mark.parametrize('stamps', [
    # A file with the outputs of the months only (in the order of their texts, February was the first one)
    ['January', 'February', 'March'],
    # The outputs of the months of a file with hourly rows (they were drawn a month later)
    [' 01/31  24:00:00', ' 02/28  24:00:00', ' 03/31  24:00:00'],
    # The hours added up
    [' 01/01  01:00:00', ' 02/01  01:00:00', ' 03/01  01:00:00'],
])
def test_the_months_are_drawn_where_they_are(stamps):
    dates, values = _plotted('monthly', stamps, Month=['01', '02', '03'])

    assert dates == [pd.Timestamp(1900, month, 1) for month in (1, 2, 3)]
    assert values == [0.0, 1.0, 2.0]


def test_the_days_that_the_table_does_not_have_leave_their_room():
    dates, values = _plotted('daily', ['12/27', '12/28', '01/02', '01/03'], Month=['12', '12', '01', '01'],
                             Day=['27', '28', '02', '03'])

    assert dates == [pd.Timestamp(1900, *day) for day in ((1, 2), (1, 3), (12, 27), (12, 28))]
    assert values == [2.0, 3.0, 0.0, 1.0]


def test_the_hours_and_the_timesteps_are_drawn_at_their_end():
    # The hour of the table is the one in which each row begins
    dates, _ = _plotted('hourly', [' 02/28  24:00:00', ' 02/29  01:00:00', ' 02/29  24:00:00'],
                        Month=['02'] * 3, Day=['28', '29', '29'], Hour=['23', '00', '23'])
    assert dates == [pd.Timestamp('1904-02-29 00:00'), pd.Timestamp('1904-02-29 01:00'),
                     pd.Timestamp('1904-03-01 00:00')]

    dates, _ = _plotted('timestep', [' 07/15  23:30:00', ' 07/15  24:00:00'], Month=['07'] * 2, Day=['15'] * 2,
                        Hour=['23', '23'], Minute=['30', '00'])
    assert dates == [pd.Timestamp('1900-07-15 23:30'), pd.Timestamp('1900-07-16 00:00')]


def test_the_rows_without_a_date_are_an_error():
    with pytest.raises(ValueError, match='time_plot cannot read the dates of the table'):
        _plotted('daily', ['07/15', 'unknown'], Month=['07', 'nan'], Day=['15', 'nan'])
