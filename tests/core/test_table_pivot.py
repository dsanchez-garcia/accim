"""Tests for Table.wrangled_table(reshaping='pivot').

Before (accim 0.x and 1.0.0 until 2026-10-31), the pivot passed ``index=self.indexcols.remove('col_to_pivot')``,
which is None, to pandas.DataFrame.pivot_table, so:
- the rows of the table were the value columns, and the values of all the variables that change other than
  vars_to_gather (such as the cities) were summed: with the tables below, 1600 Wh of cooling for CM_0, the sum
  of Aberdeen (600) and London (1000);
- with monthly (or shorter) frequencies, the columns were named '<value>_<month>[Month', but the baseline was
  looked for without the month and the comparisons used '<value>_<month>_Month': wrangled_table asked for the
  baseline again, and then stopped with KeyError;
- it added 'col_to_pivot' to self.df and self.indexcols, and left it in self.df when it failed;
- the variables entered when asked (vars_to_gather not available) were not used (also with 'unstack').

And until 2026-12-29 the combinations that were not simulated had a 0, and so a saving of 100 % in the comparisons.

The CSV files have the names of the outputs of the VRF system of accim, and made-up values. A fake IDF replaces
the IDF that Table reads.
"""
import builtins
from types import SimpleNamespace

import pandas as pd
import pytest

import accim.sim.accis
from accim.data.postprocessing.main import Table

pytestmark = pytest.mark.filterwarnings('ignore::pandas.errors.PerformanceWarning')

ZONE = 'Block1:Zone1'
OUTPUTS = [f'{ZONE.upper()} VRF INDOOR UNIT DX COOLING COIL:Cooling Coil Total Cooling Rate [W](Hourly)',
           f'{ZONE.upper()} VRF INDOOR UNIT DX HEATING COIL:Heating Coil Heating Rate [W](Hourly)']
COOLING = 'Building_Total_Cooling Energy Demand (Wh) (summed)'
HEATING = 'Building_Total_Heating Energy Demand (Wh) (summed)'
# Two hours of January and one of February
DATES = [' 01/15  01:00:00', ' 01/15  02:00:00', ' 02/15  01:00:00']
# The cooling and heating rates (W) of each hour, with each comfort mode, in the present weather of each city
VALUES = {
    ('CM_0', 'Aberdeen'): ([100.0, 200.0, 300.0], [500.0, 300.0, 200.0]),
    ('CM_3', 'Aberdeen'): ([50.0, 50.0, 100.0], [100.0, 100.0, 50.0]),
    ('CM_0', 'London'): ([400.0, 400.0, 200.0], [100.0, 100.0, 200.0]),
    ('CM_3', 'London'): ([100.0, 300.0, 100.0], [50.0, 50.0, 100.0]),
}
HVAC = 'HM_2[VC_0[VO_0[MT_50[MW_50'


class _Obj(SimpleNamespace):
    """An eppy-like object: its fields can be read as attributes or as items."""

    def __getitem__(self, field):
        return getattr(self, field)


class _ObjectClasses(dict):
    """The idfobjects of eppy: the class names do not depend on the case, and missing classes raise KeyError."""

    def __getitem__(self, key):
        return super().__getitem__(key.upper())


def _building():
    """The IDF that Table reads: one occupied zone, with its occupants and its thermostat."""
    objects = _ObjectClasses({c: [] for c in ['ZONE', 'SPACE', 'SPACELIST', 'PEOPLE', 'ZONECONTROL:THERMOSTAT']})
    objects['ZONE'].append(_Obj(key='ZONE', Name=ZONE))
    objects['PEOPLE'].append(
        _Obj(key='PEOPLE', Name=f'People {ZONE}', Zone_or_ZoneList_or_Space_or_SpaceList_Name=ZONE))
    objects['ZONECONTROL:THERMOSTAT'].append(
        _Obj(key='ZONECONTROL:THERMOSTAT', Name=f'{ZONE} Thermostat', Zone_or_ZoneList_Name=ZONE))
    return SimpleNamespace(idfobjects=objects)


def _csv_name(comf_mod, city, scenario='Present', hvac=HVAC):
    return f'Model[CS_INT EN16798[CA_3[{comf_mod}[{hvac}[AT_0.1[NS_X[United-Kingdom_{city}_{scenario}.csv'


def _files(cities=('Aberdeen', 'London'), scenarios=('Present',)):
    """{CSV name: (cooling, heating)}; the rates of a future scenario are twice those of the present weather."""
    files = {}
    for (comf_mod, city), (cooling, heating) in VALUES.items():
        if city in cities:
            for factor, scenario in enumerate(scenarios, start=1):
                files[_csv_name(comf_mod, city, scenario)] = ([factor * v for v in cooling],
                                                              [factor * v for v in heating])
    return files


def _table(tmp_path, monkeypatch, files=None, frequency='runperiod'):
    """A Table of the CSV files, with the building totals of cooling and heating as values (format_table)."""
    files = _files() if files is None else files
    for name, values in files.items():
        lines = [','.join(['Date/Time', *OUTPUTS])]
        lines += [','.join([date, *(str(v[hour]) for v in values)]) for hour, date in enumerate(DATES)]
        (tmp_path / name).write_text('\n'.join(lines) + '\n', encoding='utf-8')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(accim.sim.accis, 'load_idf', lambda idf_path: _building())
    table = Table(
        datasets=sorted(files), source_frequency='hourly', frequency=frequency, frequency_agg_func='sum',
        standard_outputs=True, level=['building'], level_agg_func=['sum'], level_excluded_zones=[],
        split_epw_names=True, normalised_energy_units=False, energy_units_in_kwh=False, idf_path='model.idf',
    )
    table.format_table(type_of_table='custom',
                       custom_cols=['Building_Total_Cooling Energy Demand', 'Building_Total_Heating Energy Demand'])
    assert table.val_cols == [COOLING, HEATING]
    return table


def _answers(monkeypatch, *answers):
    """Answer the questions of Table with answers, and fail if it asks more; return the questions asked."""
    remaining = list(answers)
    asked = []

    def ask(prompt=''):
        asked.append(prompt)
        if not remaining:
            pytest.fail(f'Unexpected question: {prompt}')
        return remaining.pop(0)

    monkeypatch.setattr(builtins, 'input', ask)
    return asked


def _assert_columns(df, expected):
    """The columns of df, in order, and their values (rounded to 2 decimals as wrangled_table does)."""
    assert list(df.columns) == list(expected)
    for column, values in expected.items():
        assert df[column].tolist() == pytest.approx(values), column


def test_pivot_has_a_row_per_city_and_the_comfort_modes_and_comparisons_in_columns(tmp_path, monkeypatch):
    table = _table(tmp_path, monkeypatch)
    _answers(monkeypatch)

    table.wrangled_table(reshaping='pivot', vars_to_gather=['ComfMod'], baseline='CM_0',
                         comparison_mode=['others compared to baseline', 'baseline compared to others'],
                         comparison_cols=['relative', 'absolute'])

    pivoted = table.wrangled_df_pivoted
    assert pivoted.index.name == 'EPW_City_or_subcountry'
    assert list(pivoted.index) == ['Aberdeen', 'London']
    assert list(pivoted.columns.names) == [None, 'col_to_pivot']
    # Aberdeen: 600 Wh of cooling with CM_0 and 200 Wh with CM_3; London: 1000 and 500
    _assert_columns(pivoted, {
        (COOLING, 'CM_0'): [600.0, 1000.0],
        (COOLING, 'CM_3'): [200.0, 500.0],
        (COOLING, '1-(CM_3/CM_0)'): [0.67, 0.5],
        (COOLING, 'CM_0 - CM_3'): [400.0, 500.0],
        (COOLING, '1-(CM_0/CM_3)'): [-2.0, -1.0],
        (COOLING, 'CM_3 - CM_0'): [-400.0, -500.0],
        (HEATING, 'CM_0'): [1000.0, 400.0],
        (HEATING, 'CM_3'): [250.0, 200.0],
        (HEATING, '1-(CM_3/CM_0)'): [0.75, 0.5],
        (HEATING, 'CM_0 - CM_3'): [750.0, 200.0],
        (HEATING, '1-(CM_0/CM_3)'): [-3.0, -1.0],
        (HEATING, 'CM_3 - CM_0'): [-750.0, -200.0],
    })


def test_pivot_does_not_change_the_table(tmp_path, monkeypatch):
    table = _table(tmp_path, monkeypatch)
    df, indexcols, val_cols = table.df.copy(), list(table.indexcols), list(table.val_cols)
    arguments = dict(reshaping='pivot', vars_to_gather=['ComfMod'], baseline='CM_0', comparison_cols=['absolute'])

    table.wrangled_table(**arguments)
    first = table.wrangled_df_pivoted
    table.wrangled_table(**arguments)

    pd.testing.assert_frame_equal(table.wrangled_df_pivoted, first)
    pd.testing.assert_frame_equal(table.df, df)
    assert table.indexcols == indexcols
    assert table.val_cols == val_cols
    # unstack, after the pivot, gives the same values
    table.wrangled_table(reshaping='unstack', vars_to_gather=['ComfMod'])
    for value in [COOLING, HEATING]:
        for comf_mod in ['CM_0', 'CM_3']:
            assert table.wrangled_df_unstacked[(value, comf_mod)].tolist() == first[(value, comf_mod)].tolist()


def test_pivot_of_a_monthly_table_has_the_months_and_the_run_period_in_columns(tmp_path, monkeypatch):
    table = _table(tmp_path, monkeypatch, frequency='monthly')
    _answers(monkeypatch)

    table.wrangled_table(reshaping='pivot', vars_to_gather=['ComfMod'], baseline='CM_0',
                         comparison_cols=['relative', 'absolute'])

    pivoted = table.wrangled_df_pivoted
    assert list(pivoted.index) == ['Aberdeen', 'London']
    _assert_columns(pivoted, {
        (COOLING, 'CM_0_01_Month'): [300.0, 800.0],
        (COOLING, 'CM_0_02_Month'): [300.0, 200.0],
        (COOLING, 'CM_3_01_Month'): [100.0, 400.0],
        (COOLING, 'CM_3_02_Month'): [100.0, 100.0],
        (COOLING, 'CM_0_Runperiod_Total'): [600.0, 1000.0],
        (COOLING, 'CM_3_Runperiod_Total'): [200.0, 500.0],
        (COOLING, '1-(CM_3/CM_0)_01_Month'): [0.67, 0.5],
        (COOLING, 'CM_0 - CM_3_01_Month'): [200.0, 400.0],
        (COOLING, '1-(CM_3/CM_0)_02_Month'): [0.67, 0.5],
        (COOLING, 'CM_0 - CM_3_02_Month'): [200.0, 100.0],
        (COOLING, '1-(CM_3/CM_0)_Runperiod_Total'): [0.67, 0.5],
        (COOLING, 'CM_0 - CM_3_Runperiod_Total'): [400.0, 500.0],
        (HEATING, 'CM_0_01_Month'): [800.0, 200.0],
        (HEATING, 'CM_0_02_Month'): [200.0, 200.0],
        (HEATING, 'CM_3_01_Month'): [200.0, 100.0],
        (HEATING, 'CM_3_02_Month'): [50.0, 100.0],
        (HEATING, 'CM_0_Runperiod_Total'): [1000.0, 400.0],
        (HEATING, 'CM_3_Runperiod_Total'): [250.0, 200.0],
        (HEATING, '1-(CM_3/CM_0)_01_Month'): [0.75, 0.5],
        (HEATING, 'CM_0 - CM_3_01_Month'): [600.0, 100.0],
        (HEATING, '1-(CM_3/CM_0)_02_Month'): [0.75, 0.5],
        (HEATING, 'CM_0 - CM_3_02_Month'): [150.0, 100.0],
        (HEATING, '1-(CM_3/CM_0)_Runperiod_Total'): [0.75, 0.5],
        (HEATING, 'CM_0 - CM_3_Runperiod_Total'): [750.0, 200.0],
    })


def test_pivot_of_an_hourly_table_sums_the_hours_of_each_month(tmp_path, monkeypatch):
    (tmp_path / 'monthly').mkdir()
    (tmp_path / 'hourly').mkdir()
    monthly = _table(tmp_path / 'monthly', monkeypatch, frequency='monthly')
    hourly = _table(tmp_path / 'hourly', monkeypatch, frequency='hourly')
    arguments = dict(reshaping='pivot', vars_to_gather=['ComfMod'], baseline='CM_0', comparison_cols=['relative'])

    monthly.wrangled_table(**arguments)
    hourly.wrangled_table(**arguments)

    assert len(hourly.df) == 3 * len(_files())
    pd.testing.assert_frame_equal(hourly.wrangled_df_pivoted, monthly.wrangled_df_pivoted)


def test_pivot_of_the_months(tmp_path, monkeypatch):
    table = _table(tmp_path, monkeypatch, frequency='monthly')

    table.wrangled_table(reshaping='pivot', vars_to_gather=['Month'], baseline='01', comparison_cols=['absolute'])

    pivoted = table.wrangled_df_pivoted
    # The dates are not rows: they have the month
    assert list(pivoted.index.names) == ['ComfMod', 'EPW_City_or_subcountry']
    assert list(pivoted.index) == [('CM_0', 'Aberdeen'), ('CM_0', 'London'), ('CM_3', 'Aberdeen'), ('CM_3', 'London')]
    _assert_columns(pivoted, {
        (COOLING, '01'): [300.0, 800.0, 100.0, 400.0],
        (COOLING, '02'): [300.0, 200.0, 100.0, 100.0],
        (COOLING, '01 - 02'): [0.0, 600.0, 0.0, 300.0],
        (HEATING, '01'): [800.0, 200.0, 200.0, 100.0],
        (HEATING, '02'): [200.0, 200.0, 50.0, 100.0],
        (HEATING, '01 - 02'): [600.0, 0.0, 150.0, 0.0],
    })


def test_pivot_without_other_variables_has_a_row_per_value_column(tmp_path, monkeypatch):
    # As shown in the sample notebook of Table: nothing but the comfort mode changes
    table = _table(tmp_path, monkeypatch, files=_files(cities=['London']))

    table.wrangled_table(reshaping='pivot', vars_to_gather=['ComfMod'], baseline='CM_0',
                         comparison_mode=['others compared to baseline'], comparison_cols=['relative', 'absolute'])

    pivoted = table.wrangled_df_pivoted
    assert list(pivoted.index) == [COOLING, HEATING]
    assert pivoted.columns.name == 'col_to_pivot'
    _assert_columns(pivoted, {
        'CM_0': [1000.0, 400.0],
        'CM_3': [500.0, 200.0],
        '1-(CM_3/CM_0)': [0.5, 0.5],
        'CM_0 - CM_3': [500.0, 200.0],
    })


def test_pivot_of_two_gathered_variables(tmp_path, monkeypatch):
    table = _table(tmp_path, monkeypatch)

    table.wrangled_table(reshaping='pivot', vars_to_gather=['ComfMod', 'EPW_City_or_subcountry'],
                         baseline='CM_0[London', comparison_cols=['absolute'])

    pivoted = table.wrangled_df_pivoted
    assert list(pivoted.index) == [COOLING, HEATING]
    _assert_columns(pivoted, {
        'CM_0[Aberdeen': [600.0, 1000.0],
        'CM_0[London': [1000.0, 400.0],
        'CM_3[Aberdeen': [200.0, 250.0],
        'CM_3[London': [500.0, 200.0],
        'CM_0[London - CM_0[Aberdeen': [400.0, -600.0],
        'CM_0[London - CM_3[Aberdeen': [800.0, 150.0],
        'CM_0[London - CM_3[London': [500.0, 200.0],
    })


def test_pivot_keeps_the_variables_of_vars_to_keep_and_sums_the_others(tmp_path, monkeypatch, capsys):
    table = _table(tmp_path, monkeypatch, files=_files(scenarios=('Present', 'RCP85-2050')))

    table.wrangled_table(reshaping='pivot', vars_to_gather=['ComfMod'])
    # All the variables that change are in the rows
    assert list(table.wrangled_df_pivoted.index.names) == ['EPW_City_or_subcountry', 'EPW_Scenario', 'EPW_Year']
    assert list(table.wrangled_df_pivoted.index) == [('Aberdeen', 'Present', 'Present'), ('Aberdeen', 'RCP85', '2050'),
                                                     ('London', 'Present', 'Present'), ('London', 'RCP85', '2050')]
    assert table.wrangled_df_pivoted[(COOLING, 'CM_0')].tolist() == [600.0, 1200.0, 1000.0, 2000.0]

    # The cooling of the present weather and of RCP85-2050 (twice the present one), summed
    table.wrangled_table(reshaping='pivot', vars_to_gather=['ComfMod'], vars_to_keep=['EPW_City_or_subcountry'])
    by_city = table.wrangled_df_pivoted
    assert list(by_city.index) == ['Aberdeen', 'London']
    _assert_columns(by_city, {
        (COOLING, 'CM_0'): [1800.0, 3000.0],
        (COOLING, 'CM_3'): [600.0, 1500.0],
        (HEATING, 'CM_0'): [3000.0, 1200.0],
        (HEATING, 'CM_3'): [750.0, 600.0],
    })

    # check_index_and_cols shows the variables of the rows, which vars_to_keep chooses: nothing is asked
    _answers(monkeypatch)
    table.wrangled_table(reshaping='pivot', vars_to_gather=['ComfMod'], check_index_and_cols=True)
    assert list(table.wrangled_df_pivoted.index.names) == ['EPW_City_or_subcountry', 'EPW_Scenario', 'EPW_Year']
    assert "EPW_Scenario: ['Present', 'RCP85']" in capsys.readouterr().out


def test_pivot_leaves_out_the_arguments_that_do_not_apply(tmp_path, monkeypatch):
    # Mixed mode (HM_2) and air conditioning (HM_0), whose ventilation arguments are 'X': VentCtrl, VSToffset,
    # MinOToffset and MaxWindSpeed change with HVACmode, so they are not rows of the table
    files = {}
    for (comf_mod, city), (cooling, heating) in VALUES.items():
        hvac = 'HM_2[VC_0[VO_0[MT_50[MW_50' if comf_mod == 'CM_0' else 'HM_0[VC_X[VO_X[MT_X[MW_X'
        files[_csv_name('CM_3', city, hvac=hvac)] = (cooling, heating)
    table = _table(tmp_path, monkeypatch, files=files)

    table.wrangled_table(reshaping='pivot', vars_to_gather=['HVACmode'], baseline='HM_2', comparison_cols=['absolute'])

    pivoted = table.wrangled_df_pivoted
    assert list(pivoted.index) == ['Aberdeen', 'London']
    _assert_columns(pivoted, {
        (COOLING, 'HM_0'): [200.0, 500.0],
        (COOLING, 'HM_2'): [600.0, 1000.0],
        (COOLING, 'HM_2 - HM_0'): [400.0, 500.0],
        (HEATING, 'HM_0'): [250.0, 200.0],
        (HEATING, 'HM_2'): [1000.0, 400.0],
        (HEATING, 'HM_2 - HM_0'): [750.0, 200.0],
    })


@pytest.mark.parametrize('reshaping', ['pivot', 'unstack'])
def test_the_baseline_is_needed_only_to_compare(tmp_path, monkeypatch, reshaping):
    table = _table(tmp_path, monkeypatch)
    # Nothing is asked
    _answers(monkeypatch)

    def result():
        return table.wrangled_df_pivoted if reshaping == 'pivot' else table.wrangled_df_unstacked

    # Without comparisons, no baseline is needed
    table.wrangled_table(reshaping=reshaping, vars_to_gather=['ComfMod'])
    assert [c[1] for c in result().columns] == ['CM_0', 'CM_3', 'CM_0', 'CM_3']

    # A baseline that is not one of the comfort modes is an error that names them (before, it was asked again)
    with pytest.raises(ValueError, match=r"baseline='CM_9' is not one of the categories to compare.*\['CM_0', 'CM_3'\]"):
        table.wrangled_table(reshaping=reshaping, vars_to_gather=['ComfMod'], baseline='CM_9',
                             comparison_cols=['absolute'])
    table.wrangled_table(reshaping=reshaping, vars_to_gather=['ComfMod'], baseline='CM_3', comparison_cols=['absolute'])
    assert result()[(COOLING, 'CM_3 - CM_0')].tolist() == [-400.0, -500.0]


@pytest.mark.parametrize('reshaping', ['pivot', 'unstack'])
def test_wrangled_table_names_the_variables_that_can_be_gathered(tmp_path, monkeypatch, reshaping):
    table = _table(tmp_path, monkeypatch)
    # Nothing is asked: a variable that the table does not have is an error that names those that it has (before,
    # the variables were asked again)
    _answers(monkeypatch)

    with pytest.raises(ValueError, match=r"not available: \['Comfort mode'\].*'ComfMod'"):
        table.wrangled_table(reshaping=reshaping, vars_to_gather=['Comfort mode'])
    with pytest.raises(ValueError, match=r"repeated: \['ComfMod'\]"):
        table.wrangled_table(reshaping=reshaping, vars_to_gather=['ComfMod', 'ComfMod'])

    table.wrangled_table(reshaping=reshaping, vars_to_gather=['ComfMod'])
    result = table.wrangled_df_pivoted if reshaping == 'pivot' else table.wrangled_df_unstacked
    assert result[(COOLING, 'CM_0')].tolist() == [600.0, 1000.0]
    assert result[(COOLING, 'CM_3')].tolist() == [200.0, 500.0]


def test_pivot_with_rename_dict_and_transpose(tmp_path, monkeypatch):
    table = _table(tmp_path, monkeypatch)

    table.wrangled_table(reshaping='pivot', vars_to_gather=['ComfMod'], baseline='CM_0',
                         comparison_cols=['relative', 'absolute'],
                         rename_dict={'CM_0': 'Static', 'CM_3': 'Adaptive'}, transpose=True)

    pivoted = table.wrangled_df_pivoted
    assert list(pivoted.columns) == ['Aberdeen', 'London']
    assert list(pivoted.index) == [(value, label) for value in [COOLING, HEATING]
                                   for label in ['Static', 'Adaptive', '1-(Adaptive/Static)', 'Static - Adaptive']]
    assert pivoted.loc[(HEATING, 'Static - Adaptive')].tolist() == [750.0, 200.0]


def test_pivot_follows_the_custom_order(tmp_path, monkeypatch):
    table = _table(tmp_path, monkeypatch)
    table.custom_order(ordered_list=['London', 'Aberdeen'], column_to_order='EPW_City_or_subcountry')
    table.custom_order(ordered_list=['CM_3', 'CM_0'], column_to_order='ComfMod')

    table.wrangled_table(reshaping='pivot', vars_to_gather=['ComfMod'], baseline='CM_0', comparison_cols=['absolute'])

    pivoted = table.wrangled_df_pivoted
    assert list(pivoted.index) == ['London', 'Aberdeen']
    _assert_columns(pivoted, {
        (COOLING, 'CM_3'): [500.0, 200.0],
        (COOLING, 'CM_0'): [1000.0, 600.0],
        (COOLING, 'CM_0 - CM_3'): [500.0, 400.0],
        (HEATING, 'CM_3'): [200.0, 250.0],
        (HEATING, 'CM_0'): [400.0, 1000.0],
        (HEATING, 'CM_0 - CM_3'): [200.0, 750.0],
    })


@pytest.mark.parametrize('reshaping, attribute', [('pivot', 'wrangled_df_pivoted'), ('stack', 'wrangled_df_stacked'),
                                                  ('unstack', 'wrangled_df_unstacked')])
def test_the_rows_that_an_order_leaves_out_are_not_in_the_tables(tmp_path, monkeypatch, reshaping, attribute):
    # An order without CM_4, and another one with a city misspelt: 'pivot' and 'unstack' had a column 'nan', and 'stack'
    # and 'unstack' stopped with a TypeError when the order left one of two values
    files = _files()
    files.update({_csv_name('CM_4', city): files[_csv_name('CM_3', city)] for city in ('Aberdeen', 'London')})
    table = _table(tmp_path, monkeypatch, files=files)
    cooling = []
    for column, order, message in (
            ('ComfMod', ['CM_3', 'CM_0'], r"does not have \['CM_4'\], whose rows have no value in it"),
            ('EPW_City_or_subcountry', ['Aberdeen', 'Londn'],
             r"has names that it does not have: \['Londn'\] and does not have \['London'\], whose rows")):
        with pytest.warns(UserWarning, match=message):
            table.custom_order(ordered_list=order, column_to_order=column)
        table.wrangled_table(reshaping=reshaping, vars_to_gather=['ComfMod'], baseline='CM_0',
                             comparison_cols=['absolute'])
        result = getattr(table, attribute)
        if reshaping == 'stack':
            values = result['values'].xs(COOLING, level='Variable')
            modes = values.index.get_level_values('ComfMod')
            cooling.append({str(mode): values[modes == mode].tolist() for mode in set(modes)})
        else:
            values = result.loc[[COOLING]] if COOLING in result.index else result[COOLING]
            cooling.append({label: values[label].tolist() for label in values if ' - ' not in label})
    assert cooling == [{'CM_0': [600, 1000], 'CM_3': [200, 500]}, {'CM_0': [600], 'CM_3': [200]}]


def _of_london(table):
    """The rows of the simulation of London with CM_3."""
    return (table.df['ComfMod'] == 'CM_3') & (table.df['EPW_City_or_subcountry'] == 'London')


@pytest.mark.parametrize('missing', ['simulation', 'output'])
def test_a_combination_without_values_has_no_saving(tmp_path, monkeypatch, missing):
    # London was not simulated with CM_3, or its simulation does not have the output of the cooling: with 'pivot', its
    # cooling was 0 Wh, and its saving, 1000 Wh and 100 %
    files = _files()
    if missing == 'simulation':
        del files[_csv_name('CM_3', 'London')]
    table = _table(tmp_path, monkeypatch, files=files)
    if missing == 'output':
        table.df.loc[_of_london(table), COOLING] = float('nan')
    given = dict(vars_to_gather=['ComfMod'], baseline='CM_0', comparison_cols=['relative', 'absolute'],
                 comparison_mode=['others compared to baseline', 'baseline compared to others'])

    table.wrangled_table(reshaping='pivot', excel_filename='pivot', **given)
    table.wrangled_table(reshaping='unstack', **given)

    pivoted, unstacked = table.wrangled_df_pivoted, table.wrangled_df_unstacked
    nan = float('nan')
    expected = {'CM_0': [600.0, 1000.0], 'CM_3': [200.0, nan], '1-(CM_3/CM_0)': [0.67, nan],
                'CM_0 - CM_3': [400.0, nan], '1-(CM_0/CM_3)': [-2.0, nan], 'CM_3 - CM_0': [-400.0, nan]}
    for label, values in expected.items():
        for result in (pivoted, unstacked):
            assert result[(COOLING, label)].tolist() == pytest.approx(values, nan_ok=True), label
    # The Excel file has empty cells there
    exported = pd.read_excel(tmp_path / 'pivot.xlsx', header=None)
    [column] = [n for n in exported.columns if exported.loc[1, n] == 'CM_3' and n < 1 + len(expected)]
    [aberdeen], [row] = ([n for n in exported.index if exported.loc[n, 0] == city] for city in ('Aberdeen', 'London'))
    assert exported.loc[aberdeen, column] == 200 and exported.loc[row, column:column + 4].isna().all()


def test_the_run_periods_of_other_months_are_not_compared(tmp_path, monkeypatch):
    # The simulation of London with CM_3 has no February: its month had a saving of 100 %, and its run period (January
    # only, 400 Wh, and 1000 Wh of January and February with CM_0) one of 60 %
    table = _table(tmp_path, monkeypatch, frequency='monthly')
    february = _of_london(table) & (table.df['Month'] == '02')
    assert february.sum() == 1
    table.df = table.df[~february]

    table.wrangled_table(reshaping='pivot', vars_to_gather=['ComfMod'], baseline='CM_0',
                         comparison_cols=['relative', 'absolute'])

    pivoted, nan = table.wrangled_df_pivoted, float('nan')
    for label, values in {'CM_3_01_Month': [100.0, 400.0], 'CM_3_02_Month': [100.0, nan],
                          'CM_0_Runperiod_Total': [600.0, 1000.0], 'CM_3_Runperiod_Total': [200.0, 400.0],
                          '1-(CM_3/CM_0)_01_Month': [0.67, 0.5], '1-(CM_3/CM_0)_02_Month': [0.67, nan],
                          '1-(CM_3/CM_0)_Runperiod_Total': [0.67, nan],
                          'CM_0 - CM_3_Runperiod_Total': [400.0, nan]}.items():
        assert pivoted[(COOLING, label)].tolist() == pytest.approx(values, nan_ok=True), label

    # The same months in the simulations of a city, although those of the other one have more: they are compared
    table.df = table.df[(table.df['EPW_City_or_subcountry'] != 'London') | (table.df['Month'] == '01')]
    table.wrangled_table(reshaping='pivot', vars_to_gather=['ComfMod'], baseline='CM_0', comparison_cols=['relative'])
    assert table.wrangled_df_pivoted[(COOLING, '1-(CM_3/CM_0)_Runperiod_Total')].tolist() == [0.67, 0.5]
    # And a city without one of the simulations has no total of it
    table.df = table.df[~_of_london(table)]
    table.wrangled_table(reshaping='pivot', vars_to_gather=['ComfMod'])
    totals = table.wrangled_df_pivoted[(COOLING, 'CM_3_Runperiod_Total')].tolist()
    assert totals == pytest.approx([200, nan], nan_ok=True)


def test_pivot_explains_what_it_needs(tmp_path, monkeypatch):
    table = _table(tmp_path, monkeypatch)

    with pytest.raises(ValueError, match='needs vars_to_gather'):
        table.wrangled_table(reshaping='pivot')
    table.format_table(type_of_table='all')
    with pytest.raises(ValueError, match='call format_table first'):
        table.wrangled_table(reshaping='pivot', vars_to_gather=['ComfMod'])


def test_the_comparisons_of_unstack_take_each_category_by_its_name(tmp_path, monkeypatch):
    # Comfort modes whose names contain those of others ('CM_0' in 'CM_0.1'). Before, the columns of the baseline
    # and of the other categories were those whose names contain the texts, so 'CM_0.1' was not compared, and the
    # comparison of 'CM_1' took the values of 'CM_1.1'
    cooling = {'CM_0': 100.0, 'CM_0.1': 80.0, 'CM_1': 60.0, 'CM_1.1': 30.0}
    files = {_csv_name(mode, 'London'): ([value] * len(DATES), [10.0] * len(DATES)) for mode, value in cooling.items()}
    table = _table(tmp_path, monkeypatch, files=files)
    _answers(monkeypatch)

    table.wrangled_table(reshaping='unstack', vars_to_gather=['ComfMod'], baseline='CM_0',
                         comparison_cols=['relative', 'absolute'])

    unstacked = table.wrangled_df_unstacked
    # The four comfort modes (in the order of their files), and each of the other three compared with the baseline
    assert sorted(label for value, label in unstacked.columns if value == COOLING) == sorted([
        'CM_0', 'CM_0.1', 'CM_1', 'CM_1.1', '1-(CM_0.1/CM_0)', 'CM_0 - CM_0.1', '1-(CM_1/CM_0)', 'CM_0 - CM_1',
        '1-(CM_1.1/CM_0)', 'CM_0 - CM_1.1'])
    # Three hours of each rate
    assert unstacked[(COOLING, 'CM_0 - CM_0.1')].tolist() == [60.0]
    assert unstacked[(COOLING, 'CM_0 - CM_1')].tolist() == [120.0]
    assert unstacked[(COOLING, 'CM_0 - CM_1.1')].tolist() == [210.0]
    assert unstacked[(COOLING, '1-(CM_1/CM_0)')].tolist() == [0.4]
    assert unstacked[(COOLING, '1-(CM_1.1/CM_0)')].tolist() == [0.7]
