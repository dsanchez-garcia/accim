"""Tests for what Table does with its arguments and with the rows of the CSV files since accim 1.2.0: it asks
nothing, reads the files of the folder given, leaves out the design days, and gives the energy of files with
outputs at each timestep.

Before, Table asked for the blocks of the zones without the pattern 'block:zone', for the zones to exclude and,
in its methods, for the variables, the baseline and the new names of the rows and columns of the figures, so it
could not run unattended; it read the CSV files of the working folder only; the rows of the design days of the
models that simulate their sizing periods were added to the totals; and the outputs in W of a file with outputs at
each timestep were added up as if each row lasted one hour. The CSV files have the names of the columns that accim
and EnergyPlus give the outputs, and made-up values; a fake IDF replaces the IDF that Table reads.
"""
import builtins

import matplotlib
import pandas as pd
import pytest

import accim.sim.accis
from accim.data.postprocessing import table_stages
from accim.data.postprocessing.main import Table, _joined

from . import test_table_columns as table_tests
from .test_table_time_plot import drawn

matplotlib.use('Agg')

pytestmark = pytest.mark.filterwarnings('ignore::pandas.errors.PerformanceWarning')

DESIGNBUILDER = table_tests.DESIGNBUILDER
ZONES_WITH_BLANKS = table_tests.ZONES_WITH_BLANKS
CSV_NAME = table_tests.CSV_NAME
ZONE_1, ZONE_2 = DESIGNBUILDER['zone_names']


@pytest.fixture(autouse=True)
def no_questions(monkeypatch):
    monkeypatch.setattr(builtins, 'input', lambda prompt='': pytest.fail(f'Unexpected question: {prompt}'))


@pytest.fixture(autouse=True)
def no_figures_left():
    yield
    import matplotlib.pyplot as plt

    plt.close('all')


def _columns(model, repeat=1, token='Hourly'):
    """The outputs of the two zones of the model (two values each), each value ``repeat`` times, at a frequency."""
    columns = table_tests._outputs(model['building'], model['ems_suffixes'])
    return {name.replace('(Hourly)', f'({token})'): [value for value in values for _ in range(repeat)]
            for name, values in columns.items()}


def _write(folder, stamps, columns, csv_name=CSV_NAME):
    folder.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({'Date/Time': stamps, **columns}).to_csv(folder / csv_name, index=False)


def _table(tmp_path, monkeypatch, model=DESIGNBUILDER, stamps=(' 01/01  01:00:00', ' 01/01  02:00:00'),
           columns=None, write=True, **kwargs):
    if write:
        _write(tmp_path, list(stamps), _columns(model) if columns is None else columns)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(accim.sim.accis, 'load_idf', lambda idf_path: model['building'])
    arguments = dict(
        datasets=[CSV_NAME], source_frequency='hourly', frequency='hourly', frequency_agg_func='sum',
        standard_outputs=True, level=['block', 'building'], level_agg_func=['sum'],
        block_zone_hierarchy=model['hierarchy'], normalised_energy_units=False, energy_units_in_kwh=False,
        idf_path='model.idf')
    arguments.update(kwargs)
    return Table(**arguments)


# Nothing is asked ------------------------------------------------------------------------------------------------

def test_no_zone_is_excluded_unless_it_is_asked_for(tmp_path, monkeypatch):
    table = _table(tmp_path, monkeypatch)

    assert table.df['Building_Total_Zone Operative Temperature (°C) (summed)'].tolist() == [52.0, 54.0]
    excluding = _table(tmp_path, monkeypatch, level_excluded_zones=[ZONE_2.lower()])
    assert excluding.df['Building_Total_Zone Operative Temperature (°C) (summed)'].tolist() == [25.0, 26.0]


def test_a_zone_to_exclude_that_is_not_occupied_is_an_error(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match=r"level_excluded_zones has zones that are not occupied zones of the "
                                         r"model: \['Block9:Zone1'\]. The occupied zones are: \['Block1:Zone1', "
                                         r"'Block1:Zone2'\]"):
        _table(tmp_path, monkeypatch, level_excluded_zones=['Block9:Zone1'])


def test_the_zones_without_a_block_need_block_zone_hierarchy(tmp_path, monkeypatch):
    # The zones 'Zone 1' and 'Zone 2' have no block in their names
    with pytest.raises(ValueError, match=r"The names of the occupied zones \['Zone 1', 'Zone 2'\] do not have the "
                                         r"pattern 'block:zone'.*block_zone_hierarchy=\{'Block1': \['Zone 1', "
                                         r"'Zone 2'\]\}"):
        _table(tmp_path, monkeypatch, model=ZONES_WITH_BLANKS, block_zone_hierarchy=None)

    table = _table(tmp_path, monkeypatch, model=ZONES_WITH_BLANKS)
    assert table.occupied_zone_list == ['BLOCK1:ZONE 1', 'BLOCK1:ZONE 2']


@pytest.mark.parametrize('hierarchy, problem', [
    ({'Block1': ['Zone 1']}, r"no block for the zones: \['Zone 2'\]"),
    ({'Block1': ['Zone 1', 'Zone 2', 'Zone 3']}, r"names that are not zones of the model: \['Zone 3'\]"),
    ({'Block1': ['Zone 1', 'Zone 2'], 'Block2': ['Zone 2']}, r"zones in more than one block: \['ZONE 2'\]"),
])
def test_block_zone_hierarchy_gives_each_zone_without_a_block_one_block(tmp_path, monkeypatch, hierarchy, problem):
    with pytest.raises(ValueError, match=f'block_zone_hierarchy has {problem}'):
        _table(tmp_path, monkeypatch, model=ZONES_WITH_BLANKS, block_zone_hierarchy=hierarchy)


def test_block_zone_hierarchy_may_have_zones_that_are_not_occupied(tmp_path, monkeypatch):
    # A corridor of the model, without occupants nor outputs, and a block that has nothing else
    building = table_tests._FakeIDF(*[obj for objects in ZONES_WITH_BLANKS['building'].idfobjects.values()
                                      for obj in objects], table_tests._Obj(key='ZONE', Name='Corridor'),
                                    table_tests._Obj(key='ZONE', Name='Attic'))
    model = {**ZONES_WITH_BLANKS, 'building': building}

    table = _table(tmp_path, monkeypatch, model=model,
                   block_zone_hierarchy={'Block1': ['Zone 1', 'Zone 2', 'Corridor'], 'Roof': ['Attic']})

    assert table.occupied_zone_list == ['BLOCK1:ZONE 1', 'BLOCK1:ZONE 2']
    assert table.block_list == ['BLOCK1']
    pd.testing.assert_frame_equal(table.df, _table(tmp_path, monkeypatch, model=ZONES_WITH_BLANKS).df)


@pytest.mark.parametrize('blocks', [['B1', 'AB1'], ['AB1', 'B1']])
def test_a_block_whose_name_is_the_end_of_that_of_another(tmp_path, monkeypatch, blocks):
    hierarchy = {blocks[0]: ['Zone 1'], blocks[1]: ['Zone 2']}
    model = table_tests._model_without_spaces(['Zone 1', 'Zone 2'], hierarchy=hierarchy)

    table = _table(tmp_path, monkeypatch, model=model, level=['block'], normalised_energy_units=True,
                   frequency='runperiod')

    # 400 Wh and 600 Wh of cooling, and 10 and 20 m2 (before, those of AB1 were divided by both areas)
    values = [table.df[f'{block}_Total_Cooling Energy Demand (Wh/m2) (summed)'].tolist() for block in blocks]
    assert values == [[pytest.approx(40.0)], [pytest.approx(30.0)]]


def _model_with_multipliers():
    """The first zone stands for 6 zones (a multiplier of 2, in a zone list of 3), and the second one for itself."""
    zones = [table_tests._Obj(**{**vars(obj), 'Multiplier': multiplier}) for obj, multiplier in
             zip(DESIGNBUILDER['building'].idfobjects['ZONE'], (2, ''))]
    building = table_tests._FakeIDF(*zones, *[obj for name, objects in DESIGNBUILDER['building'].idfobjects.items()
                                              for obj in objects if name != 'ZONE'])
    building.idfobjects['ZONELIST'] = [table_tests._Obj(key='ZONELIST', Name='Floors',
                                                       fieldvalues=['ZONELIST', 'Floors', ZONE_1.upper()])]
    building.idfobjects['ZONEGROUP'] = [table_tests._Obj(key='ZONEGROUP', Name='Tower', Zone_List_Name='FLOORS',
                                                        Zone_List_Multiplier=3)]
    return {**DESIGNBUILDER, 'building': building}


def test_the_zones_with_multipliers_count_as_many_times(tmp_path, monkeypatch):
    model = _model_with_multipliers()
    columns = _columns(DESIGNBUILDER)
    columns['Whole Building:Facility Total HVAC Electricity Demand Rate [W](Hourly)'] = [800.0, 800.0]
    # EnergyPlus gives the energy of the systems of the first zone for the 6 zones
    for name in columns:
        if 'ZONE1' in name and 'VRF' in name:
            columns[name] = [6 * value for value in columns[name]]

    table = _table(tmp_path, monkeypatch, model=model, columns=columns, normalised_energy_units=True,
                   level_agg_func=['sum', 'mean'])

    values = {column: table.df[column].tolist() for column in table.df.columns}
    # The columns of the zone are those of one zone (100 and 300 Wh, and 10 m2)
    assert values[f'{ZONE_1}_Zone Floor Area (m2)'] == [10.0, 10.0]
    assert values[f'{ZONE_1}_Cooling Energy Demand (Wh/m2)'] == pytest.approx([10.0, 30.0])
    assert values[f'{ZONE_1}_Total Energy Consumption (Wh/m2) (summed)'] == pytest.approx([3.0, 6.0])
    for group in ('Block1', 'Building'):
        # 6 zones of 10 m2 and 1 of 20 m2
        assert values[f'{group}_Total_Zone Floor Area (m2) (summed)'] == [80.0, 80.0]
        assert values[f'{group}_Total_Cooling Energy Demand (Wh/m2) (summed)'] == pytest.approx(
            [(600 + 200) / 80, (1800 + 400) / 80])
        assert values[f'{group}_Total_Comfortable Hours_No Applicability (h) (summed)'] == [7.0, 1.0]
        assert values[f'{group}_Total_Zone Operative Temperature (°C) (mean)'] == pytest.approx(
            [(6 * 25 + 27) / 7, (6 * 26 + 28) / 7])
    assert values['Whole Building Facility Total HVAC Electricity Demand Rate (Wh/m2)'] == [10.0, 10.0]
    # Without the block and building values too
    alone = _table(tmp_path, monkeypatch, model=model, write=False, normalised_energy_units=True, level=[])
    assert alone.df['Whole Building Facility Total HVAC Electricity Demand Rate (Wh/m2)'].tolist() == [10.0, 10.0]


@pytest.mark.parametrize('arguments, message', [
    (dict(frequency='timestep'), "frequency='timestep' is shorter than source_frequency='hourly'"),
    (dict(source_frequency='hour'), "source_frequency='hour' is not valid"),
    (dict(frequency=None), 'frequency=None is not valid'),
    (dict(frequency_agg_func='max'), "frequency_agg_func='max' is not valid: it can be 'sum' or 'mean'"),
    (dict(source_frequency='daily', frequency='daily'), "has no outputs at the frequency 'daily'"),
])
def test_the_frequencies_are_checked_before_anything_is_read(tmp_path, monkeypatch, arguments, message):
    with pytest.raises(ValueError, match=message):
        _table(tmp_path, monkeypatch, **arguments)


def test_the_sum_is_the_default_of_frequency_agg_func(tmp_path, monkeypatch):
    table = _table(tmp_path, monkeypatch, frequency='runperiod', frequency_agg_func=None)

    assert table.df[f'{ZONE_1}_Comfortable Hours_No Applicability (h)'].tolist() == [1.0]
    assert table.df[f'{ZONE_1}_Zone Operative Temperature (°C)'].tolist() == [25.5]


# The folder and the IDF ------------------------------------------------------------------------------------------

def test_the_csv_files_of_another_folder(tmp_path, monkeypatch):
    results = tmp_path / 'results'
    _write(results, [' 01/01  01:00:00', ' 01/01  02:00:00'], _columns(DESIGNBUILDER))
    (results / 'ModelTable.csv').write_text('not the outputs of a simulation')

    table = _table(tmp_path, monkeypatch, write=False, datasets=None, path=results)

    assert table.df['Source'].tolist() == [CSV_NAME[:-len('.csv')]] * 2
    assert table.df['Model'].tolist() == ['Model'] * 2
    # And the files named, in that folder
    named = _table(tmp_path, monkeypatch, write=False, datasets=[CSV_NAME], path=str(results))
    pd.testing.assert_frame_equal(named.df, table.df)


def test_the_idf_beside_the_csv_file_is_read_when_no_idf_is_given(tmp_path, monkeypatch):
    _write(tmp_path, [' 01/01  01:00:00', ' 01/01  02:00:00'], _columns(DESIGNBUILDER))
    idf = tmp_path / (CSV_NAME.rsplit('[', 1)[0] + '.idf')
    idf.write_text('Version,\n    25.1;\n')
    read = []
    monkeypatch.chdir(tmp_path)

    def load_idf(idf_path):
        read.append(idf_path)
        return DESIGNBUILDER['building']

    monkeypatch.setattr(accim.sim.accis, 'load_idf', load_idf)
    table = Table(datasets=[CSV_NAME], source_frequency='hourly', frequency='hourly', level=['building'],
                  level_agg_func=['sum'])

    assert read == [idf.name]
    assert table.occupied_zone_list == [ZONE_1, ZONE_2]


def test_without_an_idf_table_says_that_it_needs_one(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match='Table needs idf_path'):
        _table(tmp_path, monkeypatch, idf_path=None)


# The rows --------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('timesteps_per_hour', [2, 6])
def test_the_energy_of_a_file_with_outputs_at_each_timestep(tmp_path, monkeypatch, timesteps_per_hour):
    # The two rates of each zone (100 and 300 W of cooling in the first one), each for half an hour
    minutes = 60 // timesteps_per_hour
    stamps = [f' 01/01  {(step * minutes) // 60:02d}:{(step * minutes) % 60:02d}:00'
              for step in range(1, timesteps_per_hour + 1)]
    columns = _columns(DESIGNBUILDER, repeat=timesteps_per_hour // 2, token='TimeStep')

    table = _table(tmp_path, monkeypatch, stamps=stamps, columns=columns, source_frequency='timestep')

    # 100 W and 300 W for half an hour each are 200 Wh (before, 100 + 300 Wh with 2 timesteps, and 1200 with 6)
    assert table.df[f'{ZONE_1}_Cooling Energy Demand (Wh)'].tolist() == pytest.approx([200.0])
    assert table.df[f'{ZONE_1}_Heating Energy Demand (Wh)'].tolist() == pytest.approx([25.0])
    assert table.df['Building_Total_Total Energy Demand (Wh) (summed)'].tolist() == pytest.approx([575.0])
    # The energy in J of each timestep is added up, as before
    assert table.df[f'{ZONE_1}_Cooling Energy Consumption (Wh)'].tolist() == \
        pytest.approx([80.0 * timesteps_per_hour / 2])
    # The temperatures are averaged, and the hours added up
    assert table.df[f'{ZONE_1}_Zone Operative Temperature (°C)'].tolist() == pytest.approx([25.5])
    assert table.df['Count'].tolist() == [timesteps_per_hour]
    assert table.df[['Month', 'Day', 'Hour', 'Minute']].values.tolist() == [['01', '01', '00', '00']]


def test_the_design_days_are_not_in_the_totals(tmp_path, monkeypatch):
    # A design day of 24 hours with other values, before the 24 hours of the run period
    hours = [f'{hour:02d}:00:00' for hour in range(1, 25)]
    stamps = [f' 07/21  {hour}' for hour in hours] + [f' 01/01  {hour}' for hour in hours]
    outputs = _columns(DESIGNBUILDER, repeat=12)
    columns = {name: [1000.0 * (1 + n) for n in range(24)] + values for name, values in outputs.items()}

    table = _table(tmp_path, monkeypatch, stamps=stamps, columns=columns, frequency='runperiod')

    # The cooling of the first zone: 12 hours at 100 W and 12 at 300 W
    assert table.df[f'{ZONE_1}_Cooling Energy Demand (Wh)'].tolist() == [4800.0]
    assert table.df['Count'].tolist() == [24]
    assert table.sizing_period_rows == {CSV_NAME: 24}
    # With them, when they are asked for
    everything = _table(tmp_path, monkeypatch, write=False, frequency='runperiod', sizing_periods=True)
    assert everything.df['Count'].tolist() == [48]
    assert everything.sizing_period_rows == {}


def test_the_air_changes_and_the_schedules_are_averaged_over_time(tmp_path, monkeypatch):
    columns = _columns(DESIGNBUILDER)
    columns['BLOCK1:ZONE1:AFN Zone Infiltration Air Change Rate [ach](Hourly)'] = [0.2, 0.6]
    columns['AHST_SCH_BLOCK1_ZONE1:Schedule Value [](Hourly)'] = [20.0, 22.0]

    # The schedules of the setpoints are standard outputs (before, they were left out: EnergyPlus writes their names
    # in capitals)
    table = _table(tmp_path, monkeypatch, columns=columns, frequency='runperiod')

    # Before, they were added up (0.8 air changes per hour and a setpoint of 42)
    assert table.df[f'{ZONE_1}_AFN Zone Infiltration Air Change Rate (ach)'].tolist() == pytest.approx([0.4])
    assert table.df[f'{ZONE_1}_AHST_Sch'].tolist() == pytest.approx([21.0])


@pytest.mark.parametrize('level', [[], ['block'], ['building']])
def test_the_electricity_of_the_whole_building_is_divided_by_its_floor_area(tmp_path, monkeypatch, level):
    columns = _columns(DESIGNBUILDER)
    columns['Whole Building:Facility Total HVAC Electricity Demand Rate [W](Hourly)'] = [300.0, 600.0]

    table = _table(tmp_path, monkeypatch, columns=columns, level=level, normalised_energy_units=True)

    # 30 m2, the floor area of the two zones (before, without 'building' in level it was not divided, and its
    # units said Wh/m2)
    column = 'Whole Building Facility Total HVAC Electricity Demand Rate (Wh/m2)'
    assert table.df[column].tolist() == pytest.approx([10.0, 20.0])


def test_other_schedules_are_not_standard_outputs(tmp_path, monkeypatch):
    columns = _columns(DESIGNBUILDER)
    columns['ACST_SCH_BLOCK1_ZONE2:Schedule Value [](Hourly)'] = [24.0, 26.0]
    columns['OFFICE_SCHEDULE BLOCK1:ZONE2:Schedule Value [](Hourly)'] = [0.0, 1.0]

    table = _table(tmp_path, monkeypatch, columns=columns)

    assert table.df[f'{ZONE_2}_ACST_Sch'].tolist() == [24.0, 26.0]
    assert not [column for column in table.df.columns if 'OFFICE' in column.upper()]


def test_the_totals_of_the_simulations_that_lack_an_output_have_no_value(tmp_path, monkeypatch):
    # A simulation with the outputs of the sample, and another one without its cooling, its hours and one of the
    # two heating coils
    stamps = [' 01/01  01:00:00', ' 01/01  02:00:00']
    columns = _columns(DESIGNBUILDER)
    other_name = CSV_NAME.replace('CM_3', 'CM_0')
    _write(tmp_path, stamps, columns)
    _write(tmp_path, stamps, {name: values for name, values in columns.items()
                              if not any(part in name for part in ('Cooling Rate', 'Comfortable Hours', 'VRF Heat Pump'))
                              and 'ZONE1 VRF INDOOR UNIT DX HEATING' not in name}, csv_name=other_name)

    table = _table(tmp_path, monkeypatch, write=False, datasets=[CSV_NAME, other_name], frequency='runperiod')

    def values(column):
        return table.df.set_index('ComfMod')[column]

    nan = pytest.approx(float('nan'), nan_ok=True)
    for column, whole in ((f'{ZONE_1}_Total Energy Demand (Wh) (summed)', 450.0),
                          (f'{ZONE_1}_Total Energy Consumption (Wh) (summed)', 90.0),
                          ('Block1_Total_Cooling Energy Demand (Wh) (summed)', 1000.0),
                          ('Building_Total_Cooling Energy Demand (Wh) (summed)', 1000.0),
                          ('Building_Total_Comfortable Hours_No Applicability (h) (summed)', 3.0)):
        assert values(column)['CM_3'] == pytest.approx(whole), column
        # Before, 0
        assert values(column)['CM_0'] == nan, column
    # The sum of the zones that have the output, as before
    assert values('Building_Total_Heating Energy Demand (Wh) (summed)').to_dict() == {'CM_3': 150.0, 'CM_0': 100.0}


def test_the_total_of_an_output_of_the_setpoints_that_a_simulation_lacks_has_no_value(tmp_path, monkeypatch):
    stamps = [' 01/01  01:00:00', ' 01/01  02:00:00']
    columns = _columns(DESIGNBUILDER)
    hours = {f'EMS:Hours Above Upper Limit_{suffix} [H](Hourly)': [1.0, 1.0] for suffix in DESIGNBUILDER['ems_suffixes']}
    other_name = CSV_NAME.replace('CM_3', 'CM_0')
    _write(tmp_path, stamps, {**columns, **hours})
    _write(tmp_path, stamps, columns, csv_name=other_name)

    table = _table(tmp_path, monkeypatch, write=False, datasets=[CSV_NAME, other_name], frequency='runperiod')

    assert table.df['Building_Total_Hours Above Upper Limit (h) (summed)'].tolist() == \
        pytest.approx([4.0, float('nan')], nan_ok=True)


def test_the_rows_that_do_not_cover_a_whole_period_are_kept_apart(tmp_path, monkeypatch, capsys):
    table = _table(tmp_path, monkeypatch, frequency='daily')

    # Two hours of a day
    assert table.rows_not_fully_aggregated['count'].tolist() == [2]
    assert len(table.rows_with_nan) == 0
    assert 'do not aggregate the rows of a whole hour, day, month or year' in capsys.readouterr().out
    # Nothing is printed when it is asked not to
    _table(tmp_path, monkeypatch, write=False, frequency='daily', verbose=False)
    assert capsys.readouterr().out == ''


@pytest.mark.parametrize('source_frequency, rows_per_day', [('timestep', 144), ('hourly', 24), ('daily', 1)])
def test_a_leap_year_is_a_whole_year(source_frequency, rows_per_day):
    """A run period of 366 days was among the rows that do not cover a whole year."""
    counts = pd.DataFrame({'count': [days * rows_per_day for days in (365, 366, 364, 367)]})
    found = table_stages.rows_not_fully_aggregated(counts, 'runperiod', source_frequency,
                                                   rows_per_hour=6 if source_frequency == 'timestep' else 1)
    assert found['count'].tolist() == [364 * rows_per_day, 367 * rows_per_day]


@pytest.mark.parametrize('names', [['ComfMod'], ['ComfMod', 'EPW'], ['ComfStand', 'ComfMod', 'EPW']])
def test_the_values_of_several_columns_are_joined_as_text(names):
    df = pd.DataFrame({'ComfStand': ['CS_INT EN16798', 'CS_INT ASHRAE55'], 'EPW': ['Seville', 'London'],
                       # As custom_order leaves a column
                       'ComfMod': pd.Categorical(['CM_3', 'CM_0'], ['CM_3', 'CM_0'], ordered=True)}, index=[5, 2])

    pd.testing.assert_series_equal(_joined(df, names), df[names].astype(str).agg('['.join, axis=1))


# The figures -----------------------------------------------------------------------------------------------------

def _hourly_table(tmp_path, monkeypatch, days=((7, 15),)):
    stamps = [f' {month:02d}/{day:02d}  {hour:02d}:00:00' for month, day in days for hour in range(1, 25)]
    columns = _columns(DESIGNBUILDER, repeat=12 * len(days))
    for comfort_mode in ('CM_0', 'CM_3'):
        _write(tmp_path, stamps, columns, csv_name=CSV_NAME.replace('CM_3', comfort_mode))
    return _table(tmp_path, monkeypatch, write=False, level=['building'], level_agg_func=['mean'],
                  datasets=[CSV_NAME.replace('CM_3', mode) for mode in ('CM_0', 'CM_3')])


def _time_plot(table, **kwargs):
    arguments = dict(
        vars_to_gather_rows=['Model'], vars_to_gather_cols=['ComfMod'],
        data_on_y_main_axis=[['Temperature', ['Building_Total_Zone Operative Temperature (°C) (mean)']]],
        colorlist_y_main_axis=[['Temperature', ['g']]], figname='figure', figsize=2, dpi=40)
    arguments.update(kwargs)
    return table.time_plot(**arguments)


def test_time_plot_reads_the_month_before_the_day(tmp_path, monkeypatch):
    # A run period that begins on 15 July: before, time_plot read the dates as day/month, and stopped
    table = _hourly_table(tmp_path, monkeypatch, days=((7, 15), (7, 16)))

    figure = _time_plot(table)

    # What the figure draws: the values of each hour at its end
    dates, values = drawn(figure.axes[0])
    assert dates == [pd.Timestamp(1900, 7, 15) + pd.Timedelta(hours=hour) for hour in range(1, 49)]
    rows = table.df[table.df['ComfMod'] == 'CM_0']
    assert values == rows['Building_Total_Zone Operative Temperature (°C) (mean)'].tolist()
    assert len(set(values)) == 2
    assert (tmp_path / 'figure.png').exists()
    # The figure is given back
    assert len(figure.axes) == 2


def test_the_figures_are_not_saved_nor_shown_unless_asked(tmp_path, monkeypatch):
    import matplotlib.pyplot as plt

    table = _hourly_table(tmp_path, monkeypatch)
    shown = []
    monkeypatch.setattr(plt, 'show', lambda *args, **kwargs: shown.append(True))

    figure = _time_plot(table, figname=None, show=False)

    assert figure is not None and not shown
    assert not list(tmp_path.glob('*.png'))
    _time_plot(table)
    assert shown == [True]
    assert (tmp_path / 'figure.png').exists()


@pytest.mark.parametrize('arguments, message', [
    (dict(vars_to_gather_rows=[]), 'vars_to_gather_rows is empty'),
    (dict(vars_to_gather_cols=['Comfort mode']),
     r"vars_to_gather_cols has variables that are not columns of the table: \['Comfort mode'\]"),
    (dict(detailed_cols=['CM_9']), r"detailed_cols has data that the table does not have: \['CM_9'\].*"
                                   r"\['CM_0', 'CM_3'\]"),
    (dict(cols_renaming_dict={'CM_9': 'Other'}),
     r"cols_renaming_dict has names that are not cols of the figure: \['CM_9'\]. They are: \['CM_0', 'CM_3'\]"),
    (dict(rows_renaming_dict={'Other': 'Model 2'}), r"rows_renaming_dict has names that are not rows of the figure"),
])
def test_the_figures_say_what_is_wrong_with_their_arguments(tmp_path, monkeypatch, arguments, message):
    table = _hourly_table(tmp_path, monkeypatch)

    with pytest.raises(ValueError, match=message):
        _time_plot(table, **arguments)


def test_the_new_names_of_some_of_the_rows_and_columns_of_subplots(tmp_path, monkeypatch):
    table = _hourly_table(tmp_path, monkeypatch)

    figure = _time_plot(table, cols_renaming_dict={'CM_3': 'Adaptive'}, show=False)

    # The columns that the dictionary does not have keep their names
    assert [axis.get_title() for axis in figure.axes[:2]] == ['CM_0', 'Adaptive']
    assert table.cols_new_names == ['CM_0', 'Adaptive']
