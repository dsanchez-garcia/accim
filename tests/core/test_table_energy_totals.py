"""The energy of the blocks, of the building and of the zones in Table, with made-up CSV files (without EnergyPlus).

Found on 2026-12-31 by comparing every number of Table with the ESO files of 36 simulations:

- the mean of the total demand and of the total consumption was that of the columns of the cooling and of the heating,
  not that of the zones: half of it;
- the totals added up every output with 'coil' in its name, or with the name of the VRF units: with the outputs of
  ``output_type='detailed'`` of accim, which have the rates of the coils that the EMS reads, the demand was double;
- the electricity of the VRF outdoor units whose names are not those of accim was in J in the block and building
  values, which said kWh;
- the energy that is not divided by a floor area (that of the equipment of no zone) had the units kWh/m2;
- the energy of the packaged terminal units, the baseboards, the unit heaters... of a zone with a multiplier was that
  of all the zones that it stands for;
- in the models with SpaceLists, the values of the building had the zones without occupants, and those of the blocks did
  not (the energy of those zones still counts in the building, which has that of all its systems);
- a zone with two coils of a kind (that of a heat pump and the supplementary one) had two columns with the same name;
- a block called J had the energy of the outdoor units of several zones, by the units of their columns (2027-01-01).
"""
import pytest

from . import test_table_arguments as arguments_tests
from . import test_table_columns as table_tests

DESIGNBUILDER, OFFICE = table_tests.DESIGNBUILDER, table_tests.OFFICE
ZONE_1, ZONE_2 = DESIGNBUILDER['zone_names']
GROUPS = ('Block1', 'Building')
#: In Wh, in the two hours of the files of the tests of Table, for its two zones
DEMAND, CONSUMPTION = table_tests.DEMAND, table_tests.CONSUMPTION

pytestmark = [pytest.mark.filterwarnings('ignore::pandas.errors.PerformanceWarning'),
              pytest.mark.filterwarnings('ignore:The floor areas and air volumes of the CSV files')]


def _table(tmp_path, monkeypatch, columns, model=DESIGNBUILDER, **kwargs):
    """Table with the outputs of the two zones, whatever they are, and the sums and means of the block and building."""
    arguments = dict(standard_outputs=False, level_agg_func=['sum', 'mean'])
    arguments.update(kwargs)
    return arguments_tests._table(tmp_path, monkeypatch, model=model, columns=columns, **arguments)


def _values(table):
    assert not table.df.columns.duplicated().any()
    return {column: table.df[column].tolist() for column in table.df.columns}


def _detailed_outputs(cooling_coil, outdoor_unit, number):
    """Other outputs of the units of a zone, which are not part of the totals, and the heating of the crankcase."""
    return {
        f'EMS:Cooling Coil Rate Read by the EMS_Block1_Zone{number} [W](Hourly)': [100.0, 300.0],
        f'EMS:Heating Coil Rate Read by the EMS_Block1_Zone{number} [W](Hourly)': [50.0, 0.0],
        f'{cooling_coil}:Cooling Coil Sensible Cooling Rate [W](Hourly)': [70.0, 200.0],
        f'{cooling_coil}:Cooling Coil Latent Cooling Rate [W](Hourly)': [30.0, 100.0],
        f'{outdoor_unit}:VRF Heat Pump Total Cooling Rate [W](Hourly)': [100.0, 300.0],
        f'{outdoor_unit}:VRF Heat Pump Terminal Unit Cooling Load Rate [W](Hourly)': [100.0, 300.0],
        f'{outdoor_unit}:VRF Heat Pump Cooling COP [W/W](Hourly)': [5.0, 5.0],
        f'{outdoor_unit}:VRF Heat Pump Crankcase Heater Electricity Energy [J](Hourly)': [0.0, 3600.0]}


@pytest.mark.parametrize('both', [False, True], ids=['', 'rate and energy'])
def test_the_totals_add_up_the_loads_of_the_coils_and_the_electricity_of_the_outdoor_units(
        tmp_path, monkeypatch, both):
    columns = arguments_tests._columns(DESIGNBUILDER)
    for number in (1, 2):
        zone = f'BLOCK1:ZONE{number}'
        columns.update(_detailed_outputs(f'{zone} VRF INDOOR UNIT DX COOLING COIL', f'VRF OUTDOOR UNIT_{zone}', number))
    if both:
        # The energy of each coil and the rate of each outdoor unit too: they count once
        for name, values in list(columns.items()):
            if 'Cooling Coil Total Cooling Rate' in name or 'Heating Coil Heating Rate' in name:
                columns[name.replace('Rate [W]', 'Energy [J]')] = [3600 * value for value in values]
            elif 'Electricity Energy' in name:
                columns[name.replace('Energy [J]', 'Rate [W]')] = [value / 3600 for value in values]

    values = _values(_table(tmp_path, monkeypatch, columns))

    # (with 1 Wh of the heater of the crankcase of each unit in the second hour)
    consumption = [[30.0, 61.0], [40.0, 101.0]]
    for zone, demanded, consumed in zip((ZONE_1, ZONE_2), DEMAND, consumption):
        assert values[f'{zone}_Total Energy Demand (Wh) (summed)'] == pytest.approx(demanded)
        assert values[f'{zone}_Total Energy Consumption (Wh) (summed)'] == pytest.approx(consumed)
    for group in GROUPS:
        # Before, the demand of the two hours was 350 + 300 + 200 and 800 + 600 + 600 Wh
        assert values[f'{group}_Total_Total Energy Demand (Wh) (summed)'] == pytest.approx([350.0, 800.0])
        assert values[f'{group}_Total_Total Energy Demand (Wh) (mean)'] == pytest.approx([175.0, 400.0])
        assert values[f'{group}_Total_Total Energy Consumption (Wh) (summed)'] == pytest.approx([70.0, 162.0])
        assert values[f'{group}_Total_Total Energy Consumption (Wh) (mean)'] == pytest.approx([35.0, 81.0])


def test_the_mean_of_the_totals_is_that_of_the_zones(tmp_path, monkeypatch):
    values = _values(_table(tmp_path, monkeypatch, arguments_tests._columns(DESIGNBUILDER), standard_outputs=True,
                            normalised_energy_units=True))
    for group in GROUPS:
        # The mean of the demand of the two zones, over the 30 m2 of both (as that of the cooling: 150 and 350 Wh)
        assert values[f'{group}_Total_Total Energy Demand (Wh/m2) (mean)'] == pytest.approx([175 / 30, 400 / 30])
        assert values[f'{group}_Total_Total Energy Consumption (Wh/m2) (mean)'] == pytest.approx([35 / 30, 80 / 30])
        assert values[f'{group}_Total_Cooling Energy Demand (Wh/m2) (mean)'] == pytest.approx([150 / 30, 350 / 30])

    # The first zone stands for 6 zones, and EnergyPlus gives the energy of its systems for all of them
    columns = {name: [6 * value for value in of_hours] if 'ZONE1' in name and 'VRF' in name else of_hours
               for name, of_hours in arguments_tests._columns(DESIGNBUILDER).items()}
    values = _values(_table(tmp_path, monkeypatch, columns, model=arguments_tests._model_with_multipliers()))
    for group in GROUPS:
        assert values[f'{group}_Total_Total Energy Demand (Wh) (summed)'] == pytest.approx([1100.0, 2300.0])
        assert values[f'{group}_Total_Total Energy Demand (Wh) (mean)'] == pytest.approx([1100 / 7, 2300 / 7])


def test_the_mean_of_the_totals_of_the_coils_of_two_air_loops(tmp_path, monkeypatch):
    """Those of the small office of EnergyPlus (2027-01-01): the cooling coil and the heating coil of a loop have
    different names, and each one counted as a zone, so the mean of the total was half of the right one."""
    columns = {name: values for name, values in arguments_tests._columns(DESIGNBUILDER).items() if 'Coil' not in name}
    for loop, cooling, heating in (('PSZ-AC:1', [100.0, 200.0], [0.0, 30.0]),
                                   ('PSZ-AC:2', [300.0, 400.0], [10.0, 0.0])):
        columns[f'{loop}_COOLC DXCOIL:Cooling Coil Total Cooling Rate [W](Hourly)'] = cooling
        columns[f'{loop}_HEATC:Heating Coil Heating Rate [W](Hourly)'] = heating
    values = _values(_table(tmp_path, monkeypatch, columns))
    for output, mean in (('Cooling', [200, 300]), ('Heating', [5, 15]), ('Total', [205, 315])):
        assert values[f'Building_Total_{output} Energy Demand (Wh) (mean)'] == pytest.approx(mean)
        assert values[f'Building_Total_{output} Energy Demand (Wh) (summed)'] == pytest.approx([2 * v for v in mean])


@pytest.mark.parametrize('unit', ['SPLIT GN1 {} COIL', 'MAIN {} COIL 1',
                                  'BLOCK1:K\u00dcCHE VRF INDOOR UNIT DX {} COIL'])
def test_the_two_coils_of_a_unit_of_no_zone_are_one_in_the_mean_of_the_demand(tmp_path, monkeypatch, unit):
    """Each coil counted as a zone, so the mean of the total demand was half in a model whose units do not have the
    names of their zones (the third case: eppy reads otherwise the names with letters that are not ASCII)."""
    columns = arguments_tests._columns(DESIGNBUILDER)
    columns[f'{unit.format("COOLING")}:Cooling Coil Total Cooling Rate [W](Hourly)'] = [1000.0, 0.0]
    columns[f'{unit.format("HEATING")}:Heating Coil Heating Rate [W](Hourly)'] = [300.0, 700.0]

    values = _values(_table(tmp_path, monkeypatch, columns))

    # The demand of the two zones (350 and 800 Wh) and that of the unit, over three: before, over four
    assert values['Building_Total_Total Energy Demand (Wh) (summed)'] == pytest.approx([1650.0, 1500.0])
    assert values['Building_Total_Total Energy Demand (Wh) (mean)'] == pytest.approx([550.0, 500.0])


@pytest.mark.parametrize('kwh', [False, True])
def test_the_electricity_of_the_outdoor_units_with_other_names(tmp_path, monkeypatch, kwh):
    # A unit of the two zones, as those of HVACTemplate, and another one with the name of a zone
    columns = {name: values for name, values in arguments_tests._columns(DESIGNBUILDER).items()
               if 'VRF Heat Pump' not in name}
    shared = 'HEAT PUMP 1:VRF Heat Pump Cooling Electricity Energy [J](Hourly)'
    columns[shared] = [7.2e6, 3.6e6]
    columns['HEAT PUMP 1:VRF Heat Pump Heating Electricity Energy [J](Hourly)'] = [0.0, 1.8e6]
    columns['UNIT OF BLOCK1:ZONE2:VRF Heat Pump Cooling Electricity Energy [J](Hourly)'] = [3.6e6, 0.0]

    values = _values(_table(tmp_path, monkeypatch, columns, energy_units_in_kwh=kwh))

    units, times = ('(kWh)', 1e-3) if kwh else ('(Wh)', 1)
    # Before, 1.08e7 J with the units (Wh) or (kWh) in the first hour
    assert values[f'Building_Total_Cooling Energy Consumption {units} (summed)'] == pytest.approx(
        [3000 * times, 1000 * times])
    assert values[f'Building_Total_Heating Energy Consumption {units} (summed)'] == pytest.approx([0, 500 * times])
    assert values[f'Block1_Total_Cooling Energy Consumption {units} (summed)'] == pytest.approx([1000 * times, 0])
    # Before, the column of the zone was in J, without units
    assert values[f'{ZONE_2}_Cooling Energy Consumption {units}'] == pytest.approx([1000 * times, 0])
    # That of the unit of the two zones stays as EnergyPlus gives it
    assert values[shared.upper()] == [7.2e6, 3.6e6]


@pytest.mark.parametrize('block', ['J', 'Hourly'])
def test_the_unit_of_two_blocks_is_not_of_the_block_called_as_its_units(tmp_path, monkeypatch, block):
    model = table_tests._model_without_spaces([f'{block}:Zone1', 'South:Zone2'], hierarchy=None)
    columns = {name: values for name, values in arguments_tests._columns(model).items() if 'VRF Heat Pump' not in name}
    columns['HEAT PUMP 1:VRF Heat Pump Cooling Electricity Energy [J](Hourly)'] = [7.2e6, 3.6e6]

    table = _table(tmp_path, monkeypatch, columns, model=model, standard_outputs=True)

    assert table.df['Building_Total_Cooling Energy Consumption (Wh) (summed)'].tolist() == [2000.0, 1000.0]
    for of_block in (block, 'South'):
        # Before, all the energy of the unit was of the block called J
        assert table.df[f'{of_block}_Total_Cooling Energy Consumption (Wh) (summed)'].isna().all()


def test_the_energy_that_is_not_divided_by_a_floor_area_has_other_units(tmp_path, monkeypatch, capsys):
    columns = {name: values for name, values in arguments_tests._columns(DESIGNBUILDER).items()
               if 'Zone Floor Area_Block1_Zone2' not in name}
    columns['MAIN COIL:Cooling Coil Total Cooling Rate [W](Hourly)'] = [5000.0, 7000.0]

    table = _table(tmp_path, monkeypatch, columns, normalised_energy_units=True, energy_units_in_kwh=True)

    values = _values(table)
    assert values[f'{ZONE_1}_Cooling Energy Demand (kWh/m2)'] == pytest.approx([0.01, 0.03])
    # Before, these two said kWh/m2
    assert values['MAIN COIL:COOLING COIL TOTAL COOLING RATE (kWh)(HOURLY)'] == pytest.approx([5.0, 7.0])
    assert values[f'{ZONE_2}_Cooling Energy Demand (kWh)'] == pytest.approx([0.2, 0.4])
    assert values[f'{ZONE_2}_Total Energy Demand (kWh) (summed)'] == pytest.approx([0.2, 0.5])
    assert not [name for name in values if name.startswith((ZONE_2, 'MAIN')) and 'kWh/m2' in name]
    printed = capsys.readouterr().out
    assert 'have not been divided by a floor area' in printed and 'so their units are (kWh):' in printed
    # With the names of EnergyPlus too
    named = _values(_table(tmp_path, monkeypatch, columns, normalised_energy_units=True, rename_cols=False))
    assert 'BLOCK1:ZONE1 VRF INDOOR UNIT DX COOLING COIL:COOLING COIL TOTAL COOLING RATE (Wh/m2)(HOURLY)' in named
    assert 'BLOCK1:ZONE2 VRF INDOOR UNIT DX COOLING COIL:COOLING COIL TOTAL COOLING RATE (Wh)(HOURLY)' in named


@pytest.mark.parametrize('output', [
    'PTAC:Zone Packaged Terminal Air Conditioner Total Cooling Rate', 'PTHP:Zone Packaged Terminal Heat Pump '
    'Electricity Rate', 'BASEBOARD:Baseboard Total Heating Rate', 'HEATER:Zone Unit Heater Heating Rate',
    'VENTILATOR:Zone Unit Ventilator Total Cooling Rate', 'WINDOW AC:Zone Window Air Conditioner Electricity Rate',
    'WSHP:Zone Water to Air Heat Pump Total Heating Rate', 'TU:Zone VRF Air Terminal Total Cooling Rate',
    'ATU:Zone Air Terminal Sensible Heating Rate', 'FAN:Fan Electricity Rate',
    'LOADS:Zone Ideal Loads Supply Air Total Heating Rate'])
def test_the_energy_of_the_systems_of_a_zone_with_a_multiplier_is_that_of_one_zone(tmp_path, monkeypatch, output):
    columns = arguments_tests._columns(DESIGNBUILDER)
    # The energy of the 6 zones that the first one stands for, and the load of one of them
    columns[f'BLOCK1:ZONE1 {output} [W](Hourly)'] = [600.0, 1200.0]
    columns['BLOCK1:ZONE1:Zone Air System Sensible Cooling Rate [W](Hourly)'] = [100.0, 200.0]

    values = _values(_table(tmp_path, monkeypatch, columns, model=arguments_tests._model_with_multipliers(),
                            normalised_energy_units=True))

    # (10 m2)
    assert values[f'BLOCK1:ZONE1 {output} (Wh/m2)(HOURLY)'.upper().replace('(WH/M2)', '(Wh/m2)')] == [10.0, 20.0]
    assert values['BLOCK1:ZONE1:ZONE AIR SYSTEM SENSIBLE COOLING RATE (Wh/m2)(HOURLY)'] == [10.0, 20.0]


@pytest.mark.parametrize('attic', ['Attic', 'Block1:Attic'])
def test_the_zones_without_occupants_of_the_models_with_space_lists_are_not_in_the_building(
        tmp_path, monkeypatch, attic):
    building = table_tests._FakeIDF(*[obj for objects in OFFICE['building'].idfobjects.values() for obj in objects],
                                    table_tests._Obj(key='ZONE', Name=attic),
                                    table_tests._Obj(key='SPACE', Name='Space 3', Zone_Name=attic, Space_Type='Plenum'))
    columns = arguments_tests._columns(OFFICE)
    columns[f'{attic.upper()}:Zone Operative Temperature [C](Hourly)'] = [40.0, 45.0]
    columns[f'{attic.upper()} PTAC COOLING COIL:Cooling Coil Total Cooling Rate [W](Hourly)'] = [1000.0, 2000.0]

    table = _table(tmp_path, monkeypatch, columns, model={**OFFICE, 'building': building})

    values = _values(table)
    assert table.occupied_zone_list == OFFICE['zone_names']
    # The building has the energy of all its systems
    assert values['Building_Total_Cooling Energy Demand (Wh) (summed)'] == pytest.approx([1300.0, 2700.0])
    assert values['Building_Total_Total Energy Demand (Wh) (summed)'] == pytest.approx([1350.0, 2800.0])
    for group in ('BLOCK1', 'Building'):
        # Before, (25 + 27 + 40) / 3 in the building
        assert values[f'{group}_Total_Zone Operative Temperature (°C) (mean)'] == [26.0, 27.0]
        assert values[f'{group}_Total_Zone Operative Temperature (°C) (summed)'] == [52.0, 54.0]
    # Its own column is in the table
    assert values[f'{attic}:Zone Operative Temperature [C](Hourly)'.upper()] == [40.0, 45.0]


def test_the_coils_of_a_zone_are_one_column(tmp_path, monkeypatch):
    columns = arguments_tests._columns(DESIGNBUILDER)
    columns['BLOCK1:ZONE1 SUPPLEMENTARY HEATING COIL:Heating Coil Heating Rate [W](Hourly)'] = [500.0, 100.0]
    columns['BLOCK1:ZONE2 SUPPLEMENTARY HEATING COIL:Heating Coil Heating Rate [W](Hourly)'] = [0.0, 300.0]

    table = _table(tmp_path, monkeypatch, columns, normalised_energy_units=True)

    values = _values(table)
    # Before, two columns with this name: (50, 0) and (500, 100) Wh in the first zone, of 10 m2
    column = f'{ZONE_1}_Heating Energy Demand (Wh/m2)'
    assert values[column] == pytest.approx([55.0, 10.0])
    assert values[f'{ZONE_2}_Heating Energy Demand (Wh/m2)'] == pytest.approx([0.0, 20.0])
    for group in GROUPS:
        assert values[f'{group}_Total_Heating Energy Demand (Wh/m2) (summed)'] == pytest.approx([550 / 30, 500 / 30])
        # The mean of the two zones, not that of the four coils
        assert values[f'{group}_Total_Heating Energy Demand (Wh/m2) (mean)'] == pytest.approx([275 / 30, 250 / 30])
    # The tables of comparison can be made (before, they were errors of pandas)
    table.format_table(type_of_table='custom', custom_cols=[column])
    table.wrangled_table(reshaping='stack')
    # Each coil has its column with the names of EnergyPlus
    named = _values(_table(tmp_path, monkeypatch, columns, rename_cols=False))
    assert named['BLOCK1:ZONE1 SUPPLEMENTARY HEATING COIL:HEATING COIL HEATING RATE (Wh)(HOURLY)'] == [500.0, 100.0]
