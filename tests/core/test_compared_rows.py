"""Tests of the comparisons of Table.wrangled_table when the categories do not have the same simulations or the same
hours (accim.data.postprocessing.compared_rows, 2026-12-31), and of the figures in the same cases.

The simulations of these tests use the same power in every hour (but where they say otherwise), so any saving comes from
what a category lacks. Before, a comfort mode that was not simulated with one of two cities had a saving of 50 % when
the cities were left out of the table, and so had the simulations of shorter run periods, those without an output, and
those that only the suffix of their names tells apart, which were added up. Nothing said it.

And the default ventilation controls of AddAccis, other in each HVAC mode, put each mode in a row of its own: no mode
was compared, without a message either.
"""
import itertools
import warnings

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest

import accim.sim.accis
from accim.data.postprocessing import compared_rows, simulation_csv
from accim.data.postprocessing.main import Table

from .test_table_pivot import COOLING, HEATING, HVAC, OUTPUTS, _building

pytestmark = pytest.mark.filterwarnings('ignore::pandas.errors.PerformanceWarning')

NAN = float('nan')
#: The cooling and the heating (W) of every hour
POWER = (100.0, 50.0)
JANUARY = [' 01/15  01:00:00', ' 01/15  02:00:00']
FEBRUARY = [' 02/15  01:00:00']
DATES = JANUARY + FEBRUARY
#: The HVAC modes with the default ventilation control of each one, and with VC_0 in both HM_1 and HM_2
BY_DEFAULT = {'HM_0': 'HM_0[VC_X[VO_X[MT_X[MW_X', 'HM_1': 'HM_1[VC_0[VO_0[MT_50[MW_50',
              'HM_2': 'HM_2[VC_4[VO_0[MT_50[MW_50'}
ONE_CONTROL = {mode: name.replace('VC_4', 'VC_0') for mode, name in BY_DEFAULT.items()}
WRANGLED = {'pivot': 'wrangled_df_pivoted', 'unstack': 'wrangled_df_unstacked', 'stack': 'wrangled_df_stacked',
            'multiindex': 'wrangled_df_multiindex'}


def _name(mode='CM_0', city='London', hvac=HVAC, tolerance='AT_0.1', suffix='NS_X', epw='United-Kingdom_{}_Present',
          category='CS_INT EN16798[CA_3'):
    return f'Model[{category}[{mode}[{hvac}[{tolerance}[{suffix}[{epw.format(city)}.csv'


def _rows(dates=tuple(DATES), power=POWER):
    return {date: power for date in dates}


def _write(folder, simulations, outputs=tuple(OUTPUTS)):
    """The CSV files of some simulations: {CSV file: {date: values of the outputs}}."""
    for name, rows in simulations.items():
        (folder / name).parent.mkdir(exist_ok=True)
        lines = [','.join(['Date/Time', *outputs])]
        lines += [','.join([date, *('' if value is None else str(value) for value in values)])
                  for date, values in rows.items()]
        (folder / name).write_text('\n'.join(lines) + '\n', encoding='utf-8')


def _made(folder, monkeypatch, simulations, frequency='runperiod', source='hourly', outputs=tuple(OUTPUTS), **kwargs):
    """A Table with the cooling and the heating of the building in some simulations (:func:`_write`)."""
    _write(folder, simulations, outputs)
    monkeypatch.setattr(accim.sim.accis, 'load_idf', lambda idf_path: _building())
    given = dict(path=str(folder), source_frequency=source, frequency=frequency, frequency_agg_func='sum',
                 standard_outputs=True, level=['building'], level_agg_func=['sum'], level_excluded_zones=[],
                 split_epw_names=True, normalised_energy_units=False, energy_units_in_kwh=False, idf_path='model.idf')
    given.update(kwargs)
    table = Table(**given)
    table.format_table(type_of_table='custom',
                       custom_cols=['Building_Total_Cooling Energy Demand', 'Building_Total_Heating Energy Demand'])
    return table


def _wrangled(table, reshaping='pivot', **kwargs):
    """The table that wrangled_table makes, which compares the comfort modes with CM_0, and its messages."""
    given = dict(vars_to_gather=['ComfMod'], baseline='CM_0', comparison_cols=['relative', 'absolute'])
    given.update(kwargs)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        table.wrangled_table(reshaping=reshaping, **given)
    # Those of accim say where the user called the table
    messages = [w for w in caught if w.category is UserWarning]
    assert all(w.filename == __file__ for w in messages)
    return getattr(table, WRANGLED[reshaping]), [str(w.message) for w in messages]


def _column(frame, label, value=COOLING):
    """The values of a column (there is a row for each value column if nothing but the categories changes)."""
    if frame.index.nlevels == 1 and value in frame.index:
        return [frame.loc[value, label]]
    return frame[(value, label)].tolist()


def _is(values, expected):
    return values == pytest.approx(expected, nan_ok=True)


def _savings(frame, of=''):
    """The columns of the relative comparisons (of one category, or all), of all the value columns and months."""
    return frame.loc[:, [str(label).startswith(f'1-({of}') for label in frame.columns.get_level_values(-1)]]


def _two_cities(without=(), tolerances=('AT_0.1', 'AT_0.5')):
    """The simulations of two comfort modes in two cities with each tolerance, but some."""
    names = [_name(mode, city, tolerance=tolerance) for mode, city, tolerance
             in itertools.product(['CM_0', 'CM_3'], ['Aberdeen', 'London'], tolerances)]
    return {name: _rows() for name in names if name not in without}


# The simulations that a category lacks ----------------------------------------------------------------------------

@pytest.mark.parametrize('compared', [True, False])
def test_a_combination_with_fewer_simulations_than_the_others_is_not_a_saving(tmp_path, monkeypatch, compared):
    # CM_3 was not simulated in Aberdeen with AT_0.1. Without the cities, their simulations are added up
    lacking = _name('CM_3', 'Aberdeen', tolerance='AT_0.1')
    table = _made(tmp_path, monkeypatch, _two_cities(without=[lacking]))
    more = {} if compared else {'comparison_cols': []}

    pivoted, [message] = _wrangled(table, vars_to_keep=['ASTtol'], **more)

    assert list(pivoted.index) == ['AT_0.1', 'AT_0.5']
    # The sums stay
    assert _column(pivoted, 'CM_0') == [600, 600] and _column(pivoted, 'CM_3') == [300, 600]
    assert "'CM_3' lacks EPW_City_or_subcountry=Aberdeen in ASTtol=AT_0.1. " in message
    if compared:
        assert _is(_column(pivoted, '1-(CM_3/CM_0)'), [NAN, 0]) and _is(_column(pivoted, 'CM_0 - CM_3'), [NAN, 0])
        assert message.endswith('They are not compared there: their comparison columns have no value (NaN).')
    else:
        assert message.endswith('Their values cannot be compared there.')
    # With a row for each city, the table shows it
    pivoted, messages = _wrangled(table, **more)
    assert _is(_column(pivoted, 'CM_3'), [NAN, 300, 300, 300]) and messages == []


@pytest.mark.parametrize('reshaping', ['pivot', 'unstack'])
@pytest.mark.parametrize('frequency', ['runperiod', 'monthly', 'daily', 'hourly'])
def test_nothing_is_said_of_the_tables_with_all_their_simulations(tmp_path, monkeypatch, reshaping, frequency):
    table = _made(tmp_path, monkeypatch, _two_cities(), frequency=frequency)

    whole, messages = _wrangled(table, reshaping)

    assert messages == []
    assert _savings(whole).size and (_savings(whole) == 0).all(axis=None)
    if reshaping == 'pivot':
        assert _wrangled(table, vars_to_keep=['ASTtol'])[1] == []
        # Nor of the rows that the user chooses, whose hours are found by their labels
        table.df = table.df[table.df['ASTtol'].isin(['AT_0.5'])]
        chosen, messages = _wrangled(table, vars_to_keep=['EPW_City_or_subcountry'])
        assert _savings(chosen).size and (_savings(chosen) == 0).all(axis=None) and messages == []


@pytest.mark.parametrize('missing', ['column', 'values'])
def test_a_simulation_without_an_output_is_told_in_the_columns_of_it(tmp_path, monkeypatch, missing):
    # The simulation of Aberdeen with CM_3 does not have the cooling, or has its column without values, which were 0
    simulations = _two_cities(tolerances=['AT_0.1'])
    lacking = _name('CM_3', 'Aberdeen')
    del simulations[lacking]
    (tmp_path / lacking).write_text('\n'.join(
        [f'Date/Time,{OUTPUTS[1]}', *(f'{date},50.0' for date in DATES)] if missing == 'column' else
        [f'Date/Time,{",".join(OUTPUTS)}', *(f'{date},,50.0' for date in DATES)]) + '\n', encoding='utf-8')
    with warnings.catch_warnings():
        # That of the reading of the values, which says that some outputs have none in some rows
        warnings.simplefilter('ignore', UserWarning)
        table = _made(tmp_path, monkeypatch, simulations)

    pivoted, [message] = _wrangled(table, vars_to_keep=['Model'])

    assert f"'CM_3' lacks EPW_City_or_subcountry=Aberdeen in column {COOLING!r}. " in message
    assert _column(pivoted, 'CM_3') == [300] and _is(_column(pivoted, '1-(CM_3/CM_0)'), [NAN])
    assert _column(pivoted, 'CM_3', HEATING) == [300] and _column(pivoted, '1-(CM_3/CM_0)', HEATING) == [0]
    # In the rows of the cities, it has no value: it was 0 Wh, a saving of 100 %
    by_city, messages = _wrangled(table)
    assert _is(_column(by_city, 'CM_3'), [NAN, 300]) and _is(_column(by_city, '1-(CM_3/CM_0)'), [NAN, 0])
    assert messages == []


@pytest.mark.parametrize('frequency', ['hourly', 'daily'])
def test_a_column_with_values_in_some_hours_only_is_compared(tmp_path, monkeypatch, frequency):
    # The degrees above a limit, which the user adds to the table: with CM_3, one hour of January and that of February
    # are above it, and with CM_0 the three (one day in January and that of February in the daily table, and two)
    hours = JANUARY if frequency == 'hourly' else [' 01/15  01:00:00', ' 01/16  01:00:00']
    simulations = {_name(mode, city): dict(zip([*hours, *FEBRUARY], power))
                   for mode, power in (('CM_0', [(40.0, 0.0), (20.0, 0.0), (20.0, 0.0)]),
                                       ('CM_3', [(30.0, 0.0), (5.0, 0.0), (15.0, 0.0)]))
                   for city in ('Aberdeen', 'London')}
    table = _made(tmp_path, monkeypatch, simulations, frequency=frequency)
    table.df['above'] = (table.df[COOLING] - 10).where(table.df[COOLING] > 10)
    table.val_cols = ['above']

    for kept, above in ((None, (40, 20, 10, 5)), (['Model'], (80, 40, 20, 10))):
        pivoted, messages = _wrangled(table, vars_to_keep=kept)
        assert messages == []
        for label, value in zip(('CM_0_01_Month', 'CM_3_01_Month', 'CM_0_02_Month', 'CM_3_02_Month'), above):
            assert set(_column(pivoted, label, 'above')) == {value}, label
        for month in ('01_Month', '02_Month', 'Runperiod_Total'):
            assert set(_column(pivoted, f'1-(CM_3/CM_0)_{month}', 'above')) == {0.5}, month
    # A shorter simulation is still told
    table.df = table.df[~((table.df['ComfMod'] == 'CM_3') & (table.df['Month'] == '01') & table.df['above'].isna())]
    pivoted, [message] = _wrangled(table)
    assert "in EPW_City_or_subcountry=Aberdeen; month 01, and 'CM_0', " in message
    assert _is(_column(pivoted, '1-(CM_3/CM_0)_01_Month', 'above'), [NAN, NAN])
    assert _column(pivoted, '1-(CM_3/CM_0)_02_Month', 'above') == [0.5, 0.5]


@pytest.mark.parametrize('reshaping', ['pivot', 'unstack'])
@pytest.mark.parametrize('name', ['category', 'month', 'row', 'found', 'My own variable'])
def test_the_variables_of_the_user_have_any_name(tmp_path, monkeypatch, reshaping, name):
    # A column that the user adds to the table and to the variables of its rows. CM_3 lacks a simulation, and those of
    # the second tolerance are shorter
    simulations = _two_cities(without=[_name('CM_3', 'Aberdeen', tolerance='AT_0.1')])
    table = _made(tmp_path, monkeypatch, {simulation: _rows(JANUARY) if 'AT_0.5' in simulation else rows
                                          for simulation, rows in simulations.items()})
    table.df[name] = table.df['ASTtol'].map({'AT_0.1': 'first', 'AT_0.5': 'second'})
    table.indexcols = [*table.indexcols, name]
    table.df = table.df.drop(columns='ASTtol')
    table.indexcols.remove('ASTtol')

    wrangled, messages = _wrangled(table, reshaping)
    assert messages == [] and list(wrangled.index.names) == ['EPW_City_or_subcountry', name]
    assert _is(_column(wrangled, '1-(CM_3/CM_0)'), [NAN, 0, 0, 0])
    if reshaping == 'pivot':
        wrangled, [message] = _wrangled(table, vars_to_keep=[name])
        assert f"'CM_3' lacks EPW_City_or_subcountry=Aberdeen in {name}=first. " in message
        assert _is(_column(wrangled, '1-(CM_3/CM_0)'), [NAN, 0])


@pytest.mark.parametrize('reshaping', ['pivot', 'unstack'])
@pytest.mark.parametrize('names, variable, rows', [
    # Two batches of simulations, of which only one has a suffix
    (dict(suffix=['NS_X', 'NS_new']), 'NameSuffix', ['NS_X', 'NS_new']),
    # Two weather files whose names have the same parts, which the table takes from them
    (dict(epw=['Spain_{}', 'Spain_{}_Present']), 'EPW', ['Spain_London', 'Spain_London_Present']),
], ids=['suffix', 'epw'])
def test_the_simulations_that_a_variable_tells_apart_have_rows_of_their_own(tmp_path, monkeypatch, reshaping, names,
                                                                          variable, rows):
    # Both batches have CM_0, and only the last one CM_3. They were added up: 600 Wh of CM_0 and 300 of CM_3
    [(field, (first, second))] = names.items()
    simulations = [_name('CM_0', **{field: first}), _name('CM_0', **{field: second}), _name('CM_3', **{field: second})]
    table = _made(tmp_path, monkeypatch, {name: _rows() for name in simulations})

    wrangled, messages = _wrangled(table, reshaping)

    assert wrangled.index.names == [variable] and list(wrangled.index) == rows
    assert _column(wrangled, 'CM_0') == [300, 300] and _is(_column(wrangled, 'CM_3'), [NAN, 300])
    assert _is(_column(wrangled, '1-(CM_3/CM_0)'), [NAN, 0]) and messages == []
    if reshaping == 'pivot':
        # And if they are added up, the table says it
        added, [message] = _wrangled(table, vars_to_keep=['Model'])
        assert _column(added, 'CM_0') == [600] and _is(_column(added, '1-(CM_3/CM_0)'), [NAN])
        assert f"'CM_3' lacks {variable}={rows[0]}. " in message
    for other in ('stack', 'multiindex'):
        assert variable in _wrangled(table, other)[0].index.names


def test_the_name_suffix_is_not_in_the_rows_if_it_changes_with_the_categories(tmp_path, monkeypatch):
    # Each comfort mode has a suffix of its own, so no two simulations have the same names without it
    table = _made(tmp_path, monkeypatch, {_name('CM_0'): _rows(), _name('CM_3', suffix='NS_new'): _rows()})
    for reshaping in ('pivot', 'unstack'):
        wrangled, messages = _wrangled(table, reshaping)
        assert _column(wrangled, '1-(CM_3/CM_0)') == [0] and messages == []


# The hours of the simulations -------------------------------------------------------------------------------------

@pytest.mark.parametrize('reshaping', ['pivot', 'unstack'])
@pytest.mark.parametrize('source', ['hourly', 'runperiod'])
def test_the_run_periods_of_other_lengths_are_not_compared(tmp_path, monkeypatch, reshaping, source):
    if source == 'hourly':
        # The simulation of CM_3 has only one of the two hours of January, and that of February
        rows, outputs, hours, energy = [_rows(), _rows(DATES[1:])], OUTPUTS, ('2 h', '3 h'), [300, 200]
    else:
        # A month, and a year: the mean power is the same
        rows = [_rows(['simdays=365']), _rows(['simdays=31'])]
        outputs = [output.replace('(Hourly)', '(RunPeriod)') for output in OUTPUTS]
        hours, energy = ('744 h', '8760 h'), [876000, 74400]
    simulations = {_name(mode, city): rows[mode == 'CM_3' and city == 'London']
                   for mode in ('CM_0', 'CM_3') for city in ('Aberdeen', 'London')}
    table = _made(tmp_path, monkeypatch, simulations, source=source, outputs=outputs)

    wrangled, [message] = _wrangled(table, reshaping)

    assert (f"'CM_3' has {hours[0]} in EPW_City_or_subcountry=London, and 'CM_0', {hours[1]}. They are not compared "
            "there" in message)
    assert _column(wrangled, 'CM_0') == [energy[0]] * 2 and _column(wrangled, 'CM_3') == energy
    # It was a saving of 33 %, or of 92 %
    assert _is(_column(wrangled, '1-(CM_3/CM_0)'), [0, NAN]) and _is(_column(wrangled, 'CM_0 - CM_3'), [0, NAN])


@pytest.mark.parametrize('frequency', ['monthly', 'daily', 'hourly'])
def test_the_months_with_fewer_hours_are_not_compared(tmp_path, monkeypatch, frequency):
    # The simulation of CM_3 has only one of the two hours (or days) of January
    january = [' 01/15  01:00:00', ' 01/16  01:00:00']
    table = _made(tmp_path, monkeypatch, {_name('CM_0'): _rows(january + FEBRUARY),
                                          _name('CM_3'): _rows(january[:1] + FEBRUARY)}, frequency=frequency)

    pivoted, [message] = _wrangled(table)

    assert "'CM_3' has 1 h in month 01, and 'CM_0', 2 h. " in message
    for label, value in {'CM_0_01_Month': 200, 'CM_3_01_Month': 100, '1-(CM_3/CM_0)_01_Month': NAN,
                         'CM_0 - CM_3_01_Month': NAN, '1-(CM_3/CM_0)_02_Month': 0, 'CM_3_Runperiod_Total': 200,
                         '1-(CM_3/CM_0)_Runperiod_Total': NAN, 'CM_0 - CM_3_Runperiod_Total': NAN}.items():
        assert _is(_column(pivoted, label), [value]), label
    # With the dates in the rows, that of the day (or of the hour) that it lacks has no value
    unstacked, messages = _wrangled(table, 'unstack')
    if frequency == 'monthly':
        assert "'CM_3' has 1 h in Month=01, and 'CM_0', 2 h. " in messages[0] and len(messages) == 1
        assert _is(_column(unstacked, '1-(CM_3/CM_0)'), [NAN, 0])
    else:
        assert messages == [] and _is(_column(unstacked, '1-(CM_3/CM_0)'), [0, NAN, 0])


def test_the_month_that_the_simulation_of_a_city_lacks(tmp_path, monkeypatch):
    # The simulation of Aberdeen with CM_3 has no February: with the cities added up, its saving was of 50 % in that
    # month and of 17 % in the run period, since the simulation of London has the two months
    simulations = _two_cities(tolerances=['AT_0.1'])
    simulations[_name('CM_3', 'Aberdeen')] = _rows(JANUARY)
    table = _made(tmp_path, monkeypatch, simulations, frequency='monthly')

    pivoted, [message] = _wrangled(table, vars_to_keep=['Model'])

    assert "'CM_3' lacks EPW_City_or_subcountry=Aberdeen in month 02. " in message
    for label, value in {'CM_0_02_Month': 200, 'CM_3_02_Month': 100, '1-(CM_3/CM_0)_01_Month': 0,
                         '1-(CM_3/CM_0)_02_Month': NAN, 'CM_0_Runperiod_Total': 600, 'CM_3_Runperiod_Total': 500,
                         '1-(CM_3/CM_0)_Runperiod_Total': NAN, 'CM_0 - CM_3_Runperiod_Total': NAN}.items():
        assert _is(_column(pivoted, label), [value]), label


@pytest.mark.parametrize('left', ['chosen', 'renumbered', 'joined', 'dropped'])
def test_the_hours_are_those_of_the_rows_that_are_left(tmp_path, monkeypatch, left):
    # The first simulation of the table is shorter than the others, and is left out of it, by the user or by drop_nan
    # (it has no heating): the hours of the others are still theirs, or they are not known
    simulations = _two_cities(tolerances=['AT_0.1'])
    simulations[_name('CM_0', 'Aberdeen')] = _rows(DATES[:1], power=(100.0, None) if left == 'dropped' else POWER)
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', UserWarning)
        table = _made(tmp_path, monkeypatch, simulations, drop_nan=left == 'dropped')
    if left == 'dropped':
        assert len(table.df) == 3
    else:
        table.df = table.df[table.df['EPW_City_or_subcountry'] == 'London']
        if left == 'renumbered':
            table.df = table.df.reset_index(drop=True)
        elif left == 'joined':
            table.df = pd.concat([table.df.iloc[:1], table.df.iloc[1:]], ignore_index=True)
    for reshaping in ('pivot', 'unstack'):
        wrangled, messages = _wrangled(table, reshaping)
        assert _column(wrangled, '1-(CM_3/CM_0)')[-1:] == [0] and messages == []


def test_the_months_are_compared_whatever_their_days(tmp_path, monkeypatch):
    # Two hours of January and one of February
    table = _made(tmp_path, monkeypatch, _two_cities(tolerances=['AT_0.1']), frequency='monthly')
    pivoted, messages = _wrangled(table, vars_to_gather=['Month'], baseline='01')
    assert _column(pivoted, '1-(02/01)') == [0.5] * 4 and messages == []


def test_the_hours_of_a_concatenated_csv_file(tmp_path, monkeypatch):
    # The file that Table writes with concatenated_csv_name has the number of rows of each simulation: their hours, if
    # they are hourly
    _write(tmp_path, {_name('CM_0'): _rows(), _name('CM_3'): _rows(JANUARY)})
    monkeypatch.chdir(tmp_path)
    Table(source_frequency='hourly', frequency='runperiod', frequency_agg_func='sum', standard_outputs=True,
          concatenated_csv_name='all')
    [written] = tmp_path.glob('all*CSVconcatenated.csv')
    table = _made(tmp_path, monkeypatch, {}, path=None, source_concatenated_csv_filepath=str(written))

    pivoted, [message] = _wrangled(table)

    assert "'CM_3' has 2 h, and 'CM_0', 3 h. " in message and _is(_column(pivoted, '1-(CM_3/CM_0)'), [NAN])


# The files that are repeated --------------------------------------------------------------------------------------

def test_a_file_that_is_twice_in_datasets_is_read_once(tmp_path, monkeypatch):
    simulations = {_name('CM_0'): _rows(), _name('CM_3'): _rows()}
    first, second = simulations
    monkeypatch.chdir(tmp_path)

    table = _made(tmp_path, monkeypatch, simulations, path=None, datasets=[second, first, str(tmp_path / second)])

    # Its energy was added up: a saving of 50 % of the other
    assert table.df['Source'].tolist() == [second[:-len('.csv')], first[:-len('.csv')]]
    pivoted, messages = _wrangled(table)
    assert _column(pivoted, 'CM_3') == [300] and _column(pivoted, '1-(CM_3/CM_0)') == [0] and messages == []


def test_the_files_with_the_same_name_in_several_folders_are_told(tmp_path, monkeypatch):
    # The table takes the names of the simulations from those of the files, so it cannot tell them apart
    repeated, other = _name('CM_0'), _name('CM_3')
    simulations = {f'{folder}/{repeated}': _rows() for folder in ('one', 'two')}
    simulations[f'one/{other}'] = _rows()

    with pytest.warns(UserWarning, match='Several folders have a CSV file with the same name') as caught:
        table = _made(tmp_path, monkeypatch, simulations, datasets=list(simulations))

    [message] = [str(w.message) for w in caught if 'same name' in str(w.message)]
    assert repr(repeated) in message and 'one' in message and 'two' in message and other not in message
    pivoted, [message] = _wrangled(table)
    assert "'CM_3' has 3 h, and 'CM_0', 6 h. " in message
    assert _column(pivoted, 'CM_0') == [600] and _is(_column(pivoted, '1-(CM_3/CM_0)'), [NAN])
    # 'unstack' does not add them up: pandas said that the index has duplicate entries
    with pytest.raises(ValueError, match='several with ComfMod=CM_0, with the same names and dates, as those of CSV'):
        _wrangled(table, 'unstack')


def test_several_rows_for_a_combination_are_an_error_of_unstack_that_names_the_variables(tmp_path, monkeypatch):
    table = _made(tmp_path, monkeypatch, _two_cities())
    with pytest.raises(ValueError, match=r"reshaping='unstack' needs one row for each combination of the values of "
                                         r"\['ComfMod', 'ASTtol'\].*with ComfMod=CM_0, ASTtol=AT_0.1, which have other "
                                         r"values of \['EPW_City_or_subcountry'\]\. Keep those variables in the rows"):
        _wrangled(table, 'unstack', vars_to_keep=['ASTtol'])


@pytest.mark.parametrize('reshaping', ['pivot', 'unstack', 'stack', 'multiindex'])
@pytest.mark.parametrize('frequency, of_the_index', [('runperiod', 'model'), ('hourly', 'hour')])
def test_the_custom_columns_are_once_in_the_table(tmp_path, monkeypatch, frequency, of_the_index, reshaping):
    """A column with several of the strings, or one of the index ('Hour'), was twice in the table, and wrangled_table
    stopped with errors of pandas or NumPy."""
    table = _made(tmp_path, monkeypatch, {_name(mode): _rows() for mode in ('CM_0', 'CM_3')}, frequency=frequency)
    table.format_table(type_of_table='custom', custom_cols=['Building_Total_Cooling Energy Demand', 'total_cooling',
                                                            'Total_Heating', of_the_index])
    assert table.val_cols == [COOLING, HEATING] and not table.df.columns.duplicated().any()

    frame, messages = _wrangled(table, reshaping)
    assert messages == []
    if frequency == 'runperiod' and reshaping in ('pivot', 'unstack'):
        assert _column(frame, 'CM_3') == [300] and _column(frame, '1-(CM_3/CM_0)', HEATING) == [0]

    with pytest.raises(ValueError, match='You have not selected any column'):
        table.format_table(type_of_table='custom', custom_cols=['Model'])


# The ventilation control of the HVAC modes ------------------------------------------------------------------------

def _hvac_modes(folder, monkeypatch, modes, controls, frequency='runperiod', cities=('Aberdeen', 'London'), **kwargs):
    """A Table of some HVAC modes, with 4, 1 and 2 times the power, and the names of their ventilation arguments."""
    power = {'HM_0': 4.0, 'HM_1': 1.0, 'HM_2': 2.0}
    folder.mkdir()
    return _made(folder, monkeypatch, {
        _name('CM_3', city, hvac=hvac): _rows(power=(100 * power[mode], 50 * power[mode]))
        for mode in modes for hvac in np.atleast_1d(controls[mode]).tolist() for city in cities},
        frequency=frequency, **kwargs)


@pytest.mark.parametrize('frequency', ['runperiod', 'monthly'])
@pytest.mark.parametrize('reshaping', ['pivot', 'unstack'])
@pytest.mark.parametrize('modes, savings', [(('HM_0', 'HM_1', 'HM_2'), {'HM_1': 0.75, 'HM_2': 0.5}),
                                            (('HM_1', 'HM_2'), {'HM_2': -1.0}), (('HM_0', 'HM_2'), {'HM_2': 0.5})])
def test_the_hvac_modes_with_their_default_ventilation_controls_are_compared(tmp_path, monkeypatch, frequency,
                                                                             reshaping, modes, savings):
    # AddAccis(hvac_mode=[0, 1, 2]) names its models HM_0[VC_X, HM_1[VC_0 and HM_2[VC_4: the control says nothing that
    # the mode does not say, but it put each mode in rows of its own, and every comparison was NaN
    given = dict(reshaping=reshaping, vars_to_gather=['HVACmode'], baseline=modes[0])
    default, messages = _wrangled(_hvac_modes(tmp_path / 'default', monkeypatch, modes, BY_DEFAULT, frequency), **given)
    one_control, _ = _wrangled(_hvac_modes(tmp_path / 'one', monkeypatch, modes, ONE_CONTROL, frequency), **given)

    assert messages == []
    # The rows and the columns are those of the simulations with one control
    pd.testing.assert_frame_equal(default, one_control)
    suffix = '_Runperiod_Total' if (reshaping, frequency) == ('pivot', 'monthly') else ''
    for mode, saving in savings.items():
        assert set(_column(default, f'1-({mode}/{modes[0]}){suffix}')) == {saving}


@pytest.mark.parametrize('reshaping', ['pivot', 'unstack'])
def test_the_ventilation_control_stays_in_the_rows_if_a_mode_has_two(tmp_path, monkeypatch, reshaping):
    controls = {**BY_DEFAULT, 'HM_2': ['HM_2[VC_0[VO_0[MT_50[MW_50', 'HM_2[VC_4[VO_0[MT_50[MW_50']}
    table = _hvac_modes(tmp_path / 'both', monkeypatch, ['HM_0', 'HM_1', 'HM_2'], controls, cities=['London'])
    given = dict(vars_to_gather=['HVACmode'], baseline='HM_0')

    wrangled, [message] = _wrangled(table, reshaping, **given)

    assert wrangled.index.names == ['VentCtrl'] and list(wrangled.index) == ['VC_0', 'VC_4', 'VC_X']
    # HM_0 is in a row of its own, so nothing is compared with it, and now the table says why
    assert _savings(wrangled).size and _savings(wrangled).isna().all(axis=None)
    assert ("Nothing is compared in the wrangled table between 'HM_0', the baseline, and 'HM_1', 'HM_2' (with other "
            "values of VentCtrl): their comparison columns have no value (NaN). To compare them, gather VentCtrl too "
            "(vars_to_gather=['HVACmode', 'VentCtrl']).") == message
    gathered, messages = _wrangled(table, reshaping, vars_to_gather=['HVACmode', 'VentCtrl'], baseline='HM_0[VC_X')
    assert _column(gathered, '1-(HM_1[VC_0/HM_0[VC_X)') == [0.75] and messages == []
    assert _column(gathered, '1-(HM_2[VC_0/HM_0[VC_X)') == _column(gathered, '1-(HM_2[VC_4/HM_0[VC_X)') == [0.5]
    # With HM_1 as the baseline, one of the rows has both, so the rest is as it was, without a message
    wrangled, [message] = _wrangled(table, reshaping, vars_to_gather=['HVACmode'], baseline='HM_1')
    assert _is(_column(wrangled, '1-(HM_2/HM_1)'), [-1, NAN, NAN]) and "and 'HM_0' (with" in message


@pytest.mark.parametrize('reshaping', ['pivot', 'unstack'])
def test_the_ventilation_control_stays_in_the_rows_if_it_is_asked_for(tmp_path, monkeypatch, reshaping):
    table = _hvac_modes(tmp_path / 'default', monkeypatch, ['HM_0', 'HM_1', 'HM_2'], BY_DEFAULT, cities=['London'])
    given = dict(vars_to_gather=['HVACmode'], baseline='HM_0')
    wrangled, [message] = _wrangled(table, reshaping, vars_to_keep=['VentCtrl'], **given)
    assert list(wrangled.index) == ['VC_0', 'VC_4', 'VC_X'] and "gather VentCtrl too" in message
    # And without the HVAC mode in the columns, it is one more variable
    for other in ('stack', 'multiindex'):
        assert {'HVACmode', 'VentCtrl'} <= set(_wrangled(table, other)[0].index.names)


@pytest.mark.parametrize('reshaping', ['pivot', 'unstack'])
@pytest.mark.parametrize('gathered, baseline, label', [
    (['ComfMod', 'HVACmode'], 'CM_3[HM_0', '1-(CM_3[HM_2/CM_3[HM_0)'),
    (['HVACmode', 'VentCtrl'], 'HM_0[VC_X', '1-(HM_2[VC_4/HM_0[VC_X)'),
])
def test_the_gathered_variables_with_one_value_are_in_the_columns(tmp_path, monkeypatch, reshaping, gathered, baseline,
                                                                label):
    # The comfort mode does not change, and the ventilation control has one value and that of the modes without any:
    # with 'unstack', pandas stopped with a KeyError, "Level ComfMod not found"
    table = _hvac_modes(tmp_path / 'default', monkeypatch, ['HM_0', 'HM_2'], BY_DEFAULT)
    wrangled, messages = _wrangled(table, reshaping, vars_to_gather=gathered, baseline=baseline)
    assert _column(wrangled, label) == [0.5, 0.5] and messages == []


# The categories that are never compared ---------------------------------------------------------------------------

@pytest.mark.parametrize('reshaping', ['pivot', 'unstack'])
def test_the_categories_that_are_in_no_row_with_the_baseline_are_told(tmp_path, monkeypatch, reshaping):
    # Each comfort standard has its own categories, so each one is in rows of its own
    standards = ['CS_INT EN16798[CA_3', 'CS_INT ASHRAE55[CA_80']
    table = _made(tmp_path, monkeypatch, {_name('CM_3', city, category=category): _rows()
                                          for category in standards for city in ('Aberdeen', 'London')})
    given = dict(vars_to_gather=['ComfStand'], baseline='CS_INT EN16798')

    wrangled, [message] = _wrangled(table, reshaping, **given)

    assert wrangled.index.names == ['CAT', 'EPW_City_or_subcountry']
    assert _savings(wrangled).size and _savings(wrangled).isna().all(axis=None)
    assert ("Nothing is compared in the wrangled table between 'CS_INT EN16798', the baseline, and 'CS_INT ASHRAE55' "
            "(with other values of CAT): their comparison columns have no value (NaN). To compare them, gather CAT too "
            "(vars_to_gather=['ComfStand', 'CAT']), or leave it out of the rows "
            "(vars_to_keep=['EPW_City_or_subcountry']).") == message
    # What it says to do
    left_out, messages = _wrangled(table, reshaping, vars_to_keep=['EPW_City_or_subcountry'], **given)
    assert _column(left_out, '1-(CS_INT ASHRAE55/CS_INT EN16798)') == [0, 0] and messages == []
    both, messages = _wrangled(table, reshaping, vars_to_gather=['ComfStand', 'CAT'], baseline='CS_INT EN16798[CA_3')
    assert _column(both, '1-(CS_INT ASHRAE55[CA_80/CS_INT EN16798[CA_3)') == [0, 0] and messages == []
    # Nothing is said if nothing is compared
    assert _wrangled(table, reshaping, vars_to_gather=['ComfStand'], comparison_cols=[])[1] == []


@pytest.mark.parametrize('cities', [('London',), ('Aberdeen', 'London')])
@pytest.mark.parametrize('reshaping', ['pivot', 'unstack'])
def test_the_categories_of_other_months_are_told_without_an_advice(tmp_path, monkeypatch, reshaping, cities):
    # The months are in the columns with 'pivot', and in the rows with 'unstack'. Gathering them, or leaving them out,
    # would compare January with February
    dates = {'CM_0': JANUARY, 'CM_3': FEBRUARY, 'CM_4': DATES}
    table = _made(tmp_path, monkeypatch, {_name(mode, city): _rows(dates[mode]) for mode in dates for city in cities},
                  frequency='monthly')
    wrangled, [message] = _wrangled(table, reshaping)
    assert message == ("Nothing is compared in the wrangled table between 'CM_0', the baseline, and 'CM_3' (with other "
                       "values of Month): their comparison columns have no value (NaN).")
    assert _savings(wrangled, 'CM_3').size and _savings(wrangled, 'CM_3').isna().all(axis=None)
    assert _savings(wrangled, 'CM_4').notna().any(axis=None)


@pytest.mark.parametrize('reshaping', ['pivot', 'unstack'])
def test_the_comparisons_without_value_for_other_reasons_are_not_told(tmp_path, monkeypatch, reshaping):
    # 1-(0/0) has no value, and the energy of both is known: 0 Wh
    table = _made(tmp_path, monkeypatch, {_name(mode, city): _rows(power=(0.0, 0.0)) for mode in ('CM_0', 'CM_3')
                                          for city in ('Aberdeen', 'London')})
    wrangled, messages = _wrangled(table, reshaping)
    assert _savings(wrangled).size and _savings(wrangled).isna().all(axis=None) and messages == []
    assert (wrangled.xs('CM_0 - CM_3', axis=1, level=1) == 0).all(axis=None)


# The figures ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('frequency, dates', [('runperiod', ''), ('hourly', ' and date')])
def test_the_figures_name_the_variables_that_are_not_gathered(tmp_path, monkeypatch, frequency, dates):
    # pandas said that the index has duplicate entries, or that the columns have duplicate values
    table = _made(tmp_path, monkeypatch, _two_cities(tolerances=['AT_0.1']), frequency=frequency)
    with pytest.raises(ValueError, match=(
            rf"The figure needs one row of the table for each subplot{dates}, and there are several with ComfMod=CM_0, "
            r"HVACmode=HM_2.*which have other values of \['EPW_City_or_subcountry'\]\. Gather those variables in "
            r"vars_to_gather_cols")):
        table.scatter_plot_with_baseline(vars_to_gather_cols=['ComfMod'], vars_to_gather_rows=['HVACmode'],
                                         baseline='CM_0', data_on_y_axis_baseline_plot=[COOLING], show=False)


def _figure(table, method):
    """A figure of the cooling of each comfort mode (columns) in each city (rows), with a best fit line in the scatter
    plots; and its warnings."""
    series = dict(data_on_y_main_axis=[['Energy', [COOLING]]], colorlist_y_main_axis=[['Energy', ['b']]])
    given = {'scatter_plot': dict(data_on_x_axis=HEATING, best_fit_deg_y_main_axis=[['Energy', [1]]], **series),
             'time_plot': series,
             'scatter_plot_with_baseline': dict(baseline='CM_0', data_on_y_axis_baseline_plot=[COOLING],
                                                colorlist_baseline_plot_data=['b'], best_fit_deg=[1])}[method]
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        figure = getattr(table, method)(vars_to_gather_cols=['ComfMod'], vars_to_gather_rows=['EPW_City_or_subcountry'],
                                        show=False, **given)
    plt.close(figure)
    messages = [w for w in caught if w.category is UserWarning]
    assert all(w.filename == __file__ for w in messages)
    return figure, [str(w.message) for w in messages]


@pytest.mark.parametrize('mode', ['CM_0', 'CM_3'])
@pytest.mark.parametrize('method, frequency', [('scatter_plot', 'hourly'), ('time_plot', 'hourly'),
                                               ('scatter_plot_with_baseline', 'hourly'),
                                               ('scatter_plot_with_baseline', 'runperiod')])
def test_a_combination_that_was_not_simulated_has_an_empty_subplot(tmp_path, monkeypatch, method, frequency, mode):
    # The figure with a baseline stopped ('x and y must be the same size'), and so did the scatter plot with its best
    # fit lines; and the time plot had no legend if the combination was that of the first subplot
    lacking = _name(mode, 'Aberdeen')
    table = _made(tmp_path, monkeypatch, _two_cities(without=[lacking], tolerances=['AT_0.1']), frequency=frequency)
    figure, messages = _figure(table, method)

    drawn = {}
    for (city, m), axes in zip(itertools.product(table.rows, table.cols), figure.axes):
        [values] = [line.get_ydata() for line in axes.lines] if method == 'time_plot' else [
            np.ma.filled(points.get_offsets().astype(float), NAN)[:, 1] for points in axes.collections]
        drawn[city, m] = values[~np.isnan(values)].tolist()
    of_simulation = [300.0] if frequency == 'runperiod' else [100.0, 100.0, 100.0]
    empty = [(city, m) for city, m in drawn if city == 'Aberdeen' and (m == mode or method.endswith('baseline'))]
    assert len(empty) == 1 and len(drawn) == (2 if method.endswith('baseline') else 4)
    assert drawn == {subplot: [] if subplot in empty else of_simulation for subplot in drawn}
    assert [text.get_text() for text in figure.legends[0].get_texts()] == [COOLING] and messages == []


@pytest.mark.parametrize('frequency, hours', [
    ('runperiod', "'CM_3' has 1 h in EPW_City_or_subcountry=Aberdeen, and 'CM_0', 3 h"),
    ('monthly', "'CM_3' has 1 h in EPW_City_or_subcountry=Aberdeen, Month=01, and 'CM_0', 2 h"),
    ('hourly', None),   # The hours that CM_3 lacks have no point
])
def test_the_figure_with_a_baseline_tells_the_points_of_other_hours(tmp_path, monkeypatch, frequency, hours):
    simulations = _two_cities(tolerances=['AT_0.1'])
    simulations[_name('CM_3', 'Aberdeen')] = _rows(DATES[:1])
    table = _made(tmp_path, monkeypatch, simulations, frequency=frequency)
    assert _figure(table, 'scatter_plot_with_baseline')[1] == ([] if hours is None else [
        f"Some categories of the figure do not have the same simulations, or the same hours, as 'CM_0': {hours}. "
        'Their values cannot be compared there.'])


# The functions ----------------------------------------------------------------------------------------------------

def _frame(**columns):
    return pd.DataFrame(columns)


def test_the_variables_of_the_rows_are_in_the_order_given():
    rows = _frame(HVACmode=['HM_0', 'HM_1', 'HM_2'], VentCtrl=['VC_X', 'VC_0', 'VC_4'], CAT=['CA_1', 'CA_2', 'CA_3'],
                  Model=['Model'] * 3)
    variables = ['Model', 'CAT', 'HVACmode', 'VentCtrl']
    assert compared_rows.index_variables(rows, variables) == ['CAT', 'HVACmode', 'VentCtrl']
    assert compared_rows.index_variables(rows, variables, ['HVACmode']) == ['CAT']
    assert compared_rows.index_variables(rows, variables, ['HVACmode'], kept=['VentCtrl']) == ['CAT', 'VentCtrl']
    assert compared_rows.index_variables(rows, variables, ['CAT']) == ['HVACmode', 'VentCtrl']
    # HM_2 with two controls, in the same category or each one in its own
    for category in ('CA_3', 'CA_1'):
        two = pd.concat([rows, rows.tail(1).assign(VentCtrl='VC_0', CAT=category)])
        assert compared_rows.index_variables(two, variables, ['HVACmode']) == ['CAT', 'VentCtrl']


@pytest.mark.parametrize('month, hours, alike', [
    ('02', (672, 696), True),      # a leap year
    ('02', (24, 48), False),
    ('01', (720, 744), False),
    ('01', (744, 744.0000001), True),
    ('01', (NAN, 744), True),      # the hours are not known
    ('01', (0.5, 0.25), False),
])
def test_the_hours_that_are_alike(month, hours, alike):
    rows = _frame(ComfMod=['CM_0', 'CM_3'], Month=[month] * 2, energy=[1.0, 1.0], city=['Seville', 'Seville'])
    for in_columns in (rows['Month'], None):
        unlike = compared_rows.unlike_cells(rows, pd.Series(hours, dtype=float), ['energy'], None, ['city'],
                                            rows['ComfMod'], month=in_columns, baseline='CM_0')
        assert unlike.cells['CM_3'].tolist() == [[[not alike]]]
        assert (unlike.message(compared=True) is None) == alike


def test_the_leap_day_of_a_run_period_of_a_year():
    rows = _frame(ComfMod=['CM_0', 'CM_3', 'CM_4'], energy=[1.0, 1.0, 1.0])
    unlike = compared_rows.unlike_cells(rows, pd.Series([8760.0, 8784.0, 8736.0]), ['energy'], None, [],
                                        rows['ComfMod'], baseline='CM_3')
    # CM_4 lacks two days
    assert {name: cells.any() for name, cells in unlike.cells.items()} == {'CM_0': False, 'CM_4': True}
    assert unlike.examples == ["'CM_4' has 8736 h, and 'CM_3', 8784 h"]


def test_the_simulations_are_not_matched_by_the_variables_that_change_with_the_categories():
    # Two simulations of each standard, with the categories of each one: nothing in common says which is which
    rows = _frame(ComfStand=['A', 'A', 'B', 'B', 'C'], CAT=['CA_1', 'CA_2', 'CA_80', 'CA_90', 'CA_70'],
                  energy=[1.0] * 5)
    unlike = compared_rows.unlike_cells(rows, pd.Series([8760.0] * 5), ['energy'], None, ['CAT'], rows['ComfStand'],
                                        baseline='A')
    assert unlike.cells['B'].tolist() == [[[False]]]
    # C only has one, so half of the hours
    assert unlike.cells['C'].tolist() == [[[True]]] and unlike.examples == ["'C' has 8760 h, and 'A', 17520 h"]


def test_the_category_with_the_most_hours_is_the_reference_without_a_baseline():
    rows = _frame(ComfMod=['CM_0', 'CM_3', 'CM_3'], city=['Seville', 'Seville', 'London'], energy=[1.0] * 3)
    for baseline in (None, 'CM_9'):
        unlike = compared_rows.unlike_cells(rows, pd.Series([24.0] * 3), ['energy'], None, ['city'], rows['ComfMod'],
                                            baseline=baseline)
        assert unlike.baseline == 'CM_3'
        assert unlike.message(compared=False) == (
            "Some categories of the wrangled table do not have the same simulations, or the same hours, as 'CM_3': "
            "'CM_0' lacks city=London. Their values cannot be compared there.")


def test_the_cells_are_in_the_order_of_the_rows_of_the_table_and_of_the_months():
    # CM_3 lacks London in summer, in the row of AT_0.5, which is the first one, and in the second month
    rows = pd.MultiIndex.from_product(
        [['CM_3', 'CM_0'], ['AT_0.1', 'AT_0.5'], ['07', '01'], ['London', 'Seville']],
        names=['ComfMod', 'ASTtol', 'Month', 'city']).to_frame(index=False)
    rows = rows.assign(energy=1.0, other=[None] * 8 + [2.0] * 8)
    rows = rows.drop(rows.index[(rows == ['CM_3', 'AT_0.5', '07', 'London', 1.0, None]).iloc[:, :4].all(axis=1)])
    index = pd.Index(['AT_0.5', 'AT_0.1'], name='ASTtol')

    unlike = compared_rows.unlike_cells(rows, pd.Series(1.0, index=rows.index), ['other', 'energy'], index, ['city'],
                                        rows['ComfMod'], month=rows['Month'], baseline='CM_0')

    # CM_3 has no value of the other output: the table shows it, so it is not told
    assert unlike.cells['CM_3'].tolist() == [[[False, False], [False, True]], [[False, False], [False, False]]]
    assert unlike.examples == ["'CM_3' lacks city=London in ASTtol=AT_0.5; month 07; column 'energy'"]
    # The rows without one of the names are not in the table
    rows['ASTtol'] = rows['ASTtol'].where(rows['ASTtol'] != 'AT_0.5')
    unlike = compared_rows.unlike_cells(rows, pd.Series(1.0, index=rows.index), ['energy'], index[1:], ['city'],
                                        rows['ComfMod'], month=rows['Month'], baseline='CM_0')
    assert unlike.cells['CM_3'].tolist() == [[[False], [False]]] and unlike.examples == []


def test_a_message_has_three_examples_at_most():
    cities = ['Aberdeen', 'London', 'Madrid', 'Seville', 'Vigo']
    rows = _frame(ComfMod=['CM_0'] * 5 + ['CM_3'], city=[*cities, 'Aberdeen'], energy=[1.0] * 6)

    def message(chosen):
        return compared_rows.unlike_cells(chosen, pd.Series(24.0, index=chosen.index), ['energy'], None, ['city'],
                                          chosen['ComfMod'], baseline='CM_0').message(compared=True)

    lacks = ["'CM_3' lacks city=" + city for city in cities[1:]]
    assert f': {"; ".join(lacks[:3])}; and others. They are' in message(rows)
    assert f': {"; ".join(lacks[:3])}. They are' in message(rows[rows['city'] != 'Vigo'])


def test_the_groups_of_some_columns_are_those_of_pandas():
    numbers = np.random.default_rng(1)
    for columns in ([numbers.integers(-1, 4, 200)], [numbers.integers(-1, most, 200) for most in (4, 50, 3)]):
        group, first = compared_rows._groups(columns)

        frame = pd.DataFrame(dict(enumerate(columns)))
        expected = frame.groupby(list(frame.columns), sort=False).ngroup()
        assert group.tolist() == expected.tolist()
        assert first.tolist() == expected.drop_duplicates().index.tolist()


@pytest.mark.parametrize('reshaping', ['pivot', 'unstack'])
def test_the_categories_are_compared_without_a_table_for_each_one(tmp_path, monkeypatch, reshaping):
    # With a table of pandas or more for each one, 500 categories took 3.3 s with 'pivot' and 1.7 s with 'unstack',
    # which took 0.6 s before their cells were compared and 0.7 and 1.0 s with arrays (measured on 2027-01-01)
    made = []
    for name in ('groupby', 'notna'):
        def counted(self, *args, _original=getattr(pd.DataFrame, name), **kwargs):
            made.append(1)
            return _original(self, *args, **kwargs)
        monkeypatch.setattr(pd.DataFrame, name, counted)

    tables_of = {}
    for categories in (3, 12):
        folder = tmp_path / str(categories)
        folder.mkdir()
        table = _made(folder, monkeypatch, {_name(city=city, tolerance=f'AT_{number}'): _rows()
                                            for number in range(categories) for city in ('Aberdeen', 'London')})
        made.clear()
        wrangled, messages = _wrangled(table, reshaping, vars_to_gather=['ASTtol'], baseline='AT_0')
        assert messages == [] and _savings(wrangled).shape[1] == 2 * (categories - 1)
        tables_of[categories] = len(made)

    assert tables_of[12] == tables_of[3]


def test_why_two_categories_are_in_no_row_together():
    names = ['CAT', 'City']
    index = pd.MultiIndex.from_tuples([('CA_1', 'London'), ('CA_1', 'Seville'), ('CA_80', 'London')], names=names)

    def why(base, other, of=index):
        return compared_rows.apart(of, np.array(base, dtype=bool), np.array(other, dtype=bool))

    assert why([1, 1, 0], [0, 1, 1]) is None            # one row has both
    assert why([1, 1, 0], [0, 0, 0]) is None            # one of them has no values
    assert why([1, 1, 0], [0, 0, 1]) == (['CAT'], True)
    assert why([1, 0, 0], [0, 1, 0]) == (['City'], True)
    assert why([0, 1, 0], [0, 0, 1]) == (['CAT', 'City'], True)
    # Two rows of London without the categories, and other combinations of the same values
    assert why([0, 1, 0], [1, 0, 1]) == (['City'], True)
    two = pd.MultiIndex.from_tuples([('CA_1', 'London'), ('CA_2', 'London'), ('CA_80', 'London')], names=names)
    assert why([1, 1, 0], [0, 0, 1], two) == (['CAT'], False)
    crossed = pd.MultiIndex.from_product([['CA_1', 'CA_2'], ['London', 'Seville']], names=names)
    reason = why([1, 0, 0, 1], [0, 1, 1, 0], crossed)
    assert reason == ([], True)
    assert compared_rows.apart_message('CM_0', {'CM_3': reason}, names, ['ComfMod'], []) == (
        "Nothing is compared in the wrangled table between 'CM_0', the baseline, and 'CM_3' (in other combinations of "
        "CAT, City): their comparison columns have no value (NaN).")
    # The month and the day say the date
    dated = ['CAT', 'Date/time', 'Month', 'Day']
    assert '(in other combinations of CAT, Month, Day)' in compared_rows.apart_message(
        'CM_0', {'CM_3': reason}, dated, ['ComfMod'], [])


def test_the_files_with_the_same_name_in_several_folders():
    assert simulation_csv.same_names_warning(['one/a.csv', 'one/b.csv', 'two/c.csv']) is None
    message = simulation_csv.same_names_warning(['one/a.csv', 'one/b.csv', 'two/a.csv', 'two/b.csv', 'c.csv'])
    assert "same name: 'a.csv' (and 1 more) is in ['one', 'two']. " in message
