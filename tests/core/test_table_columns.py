"""Tests for the zone totals, the block totals and the normalised energy units of Table.

Found on 2026-10-19 with the annual results of the sample models simulated with EnergyPlus 25.1 (vrf_ac and
vrf_mm). In the OpenStudio models (one space per zone, the occupants in a SpaceList named like the Space Type of
the spaces), where Table names the zones after their spaces, Table:
- gave 0 in the columns '<zone>_Total Energy Demand (Wh) (summed)' and '<zone>_Total Energy Consumption (Wh)
  (summed)', because it looked for the outputs of the HVAC system of each zone with the name of the zone after
  renaming the zones after their spaces;
- when the names of the spaces have blanks (as the default names of OpenStudio, 'Space 1'), did not give the
  block to the EMS outputs of the zones, which end with '<Space>_<People>' with the blanks replaced by '_', so
  the block totals of these outputs were 0 (comfort hours, floor area and air volume) and the block totals of
  energy, divided by a floor area of 0, were inf;
- with normalised_energy_units=True (the default), stopped with IndexError when the names of the zones have no
  colon (as those of the sample OSM_TestResidentialUnit_v01_onlygeometry, 'Floor_1_Zone'), because it looked
  for the floor area of each zone with the name of the zone, which no floor area column has.

In all the models, Table:
- labelled the energy of each zone kWh/m2 (or Wh/m2) with normalised_energy_units=True, but did not divide it by
  the floor area of the zone (only the zone totals of the zones whose names have no colon);
- kept the raw names of the EMS outputs of the zones of DesignBuilder models
  ('EMS:COMFORTABLE HOURS_NO APPLICABILITY_BLOCK1_ZONE1 [H](HOURLY)'), and of the zones without Space objects
  whose names have blanks ('Zone 1'), which, as those of the spaces with blanks, did not get the block;
- found the columns of each zone, and of each block, by the names they contain, so the zone total of
  'Block1:Zone1' added up the outputs of 'Block1:Zone10', and the block totals of 'Block1' those of 'Block10'.

The CSV files have the names of the columns that accim and EnergyPlus give the outputs, and made-up values. A
fake IDF replaces the IDF that Table reads.
"""
from types import SimpleNamespace

import pandas as pd
import pytest

import accim.sim.accis
from accim.data.postprocessing.main import Table, _longest_name_in
from accim.sim.targets import resolve_targets, sanitize_ems_name


class _Obj(SimpleNamespace):
    """An eppy-like object: its fields can be read as attributes or as items."""

    def __getitem__(self, field):
        return getattr(self, field)


class _ObjectClasses(dict):
    """The idfobjects of eppy: the class names do not depend on the case, and missing classes raise KeyError."""

    def __getitem__(self, key):
        return super().__getitem__(key.upper())


class _FakeIDF:
    """A minimal IDF with the classes that Table and accim read to find the occupied zones."""

    CLASSES = ['ZONE', 'SPACE', 'SPACELIST', 'PEOPLE', 'ZONECONTROL:THERMOSTAT']

    def __init__(self, *objects):
        self.idfobjects = _ObjectClasses({c: [] for c in self.CLASSES})
        for obj in objects:
            self.idfobjects[obj.key].append(obj)


def _zone(name):
    return [_Obj(key='ZONE', Name=name),
            _Obj(key='ZONECONTROL:THERMOSTAT', Name=f'{name} Thermostat', Zone_or_ZoneList_Name=name)]


def _openstudio_model(zones, spaces, space_type, people):
    """One space per zone, and one People object assigned to a SpaceList named like the Space Type of the spaces."""
    return _FakeIDF(
        *[obj for zone in zones for obj in _zone(zone)],
        *[_Obj(key='SPACE', Name=space, Zone_Name=zone, Space_Type=space_type) for zone, space in zip(zones, spaces)],
        _Obj(key='SPACELIST', Name=space_type, fieldvalues=['SPACELIST', space_type, *spaces]),
        _Obj(key='PEOPLE', Name=people, Zone_or_ZoneList_or_Space_or_SpaceList_Name=space_type),
    )


# The sample OSM_TestResidentialUnit_v01_onlygeometry: the names of the zones have no colon, and those of the
# spaces have no blanks
RESIDENTIAL = dict(
    building=_openstudio_model(['Floor_1_Zone', 'Floor_2_Zone'], ['Floor_1', 'Floor_2'],
                               'Residential - Living Space', 'Residential Living Occupants'),
    ems_suffixes=['Floor_1_Residential_Living_Occupants', 'Floor_2_Residential_Living_Occupants'],
    hierarchy={'Residential': ['Floor_1', 'Floor_2']},
    zone_names=['RESIDENTIAL:FLOOR_1', 'RESIDENTIAL:FLOOR_2'],
    block='RESIDENTIAL',
)
# The default names of OpenStudio: the names of the spaces have blanks
OFFICE = dict(
    building=_openstudio_model(['Thermal Zone 1', 'Thermal Zone 2'], ['Space 1', 'Space 2'], 'Office',
                               'Office People'),
    ems_suffixes=['Space_1_Office_People', 'Space_2_Office_People'],
    hierarchy={'Block1': ['Space 1', 'Space 2']},
    zone_names=['BLOCK1:SPACE 1', 'BLOCK1:SPACE 2'],
    block='BLOCK1',
)
OPENSTUDIO_MODELS = pytest.mark.parametrize('model', [RESIDENTIAL, OFFICE], ids=['residential', 'office'])


def _model_without_spaces(zones, hierarchy=None):
    """No Space objects, and one People object assigned to each zone, as in the DesignBuilder models."""
    return dict(
        building=_FakeIDF(*[obj for zone in zones for obj in _zone(zone)],
                          *[_Obj(key='PEOPLE', Name=f'People {zone}', Zone_or_ZoneList_or_Space_or_SpaceList_Name=zone)
                            for zone in zones]),
        ems_suffixes=[sanitize_ems_name(zone) for zone in zones],
        hierarchy=hierarchy,
        zone_names=[f'{block.upper()}:{zone.upper()}' for block, block_zones in hierarchy.items()
                    for zone in block_zones] if hierarchy else zones,
    )


# The DesignBuilder models, whose zones have the pattern block:zone
DESIGNBUILDER = _model_without_spaces(['Block1:Zone1', 'Block1:Zone2'])
# Zones without Space objects whose names have blanks and no block
ZONES_WITH_BLANKS = _model_without_spaces(['Zone 1', 'Zone 2'], hierarchy={'Block1': ['Zone 1', 'Zone 2']})

# The hourly values of the outputs of each zone, for two hours: the energy of the VRF system in W (the indoor
# units) and in J (the outdoor unit)
ZONE_VALUES = [
    dict(area=10.0, volume=30.0, comfortable=[1.0, 0.0], temperature=[25.0, 26.0], cooling=[100.0, 300.0],
         heating=[50.0, 0.0], cooling_electricity=[20.0 * 3600, 60.0 * 3600], heating_electricity=[10.0 * 3600, 0.0]),
    dict(area=20.0, volume=60.0, comfortable=[1.0, 1.0], temperature=[27.0, 28.0], cooling=[200.0, 400.0],
         heating=[0.0, 100.0], cooling_electricity=[40.0 * 3600, 80.0 * 3600], heating_electricity=[0.0, 20.0 * 3600]),
]
# In Wh: the demand (cooling and heating of the indoor units) and the consumption (outdoor unit) of each zone
DEMAND = [[150.0, 300.0], [200.0, 500.0]]
CONSUMPTION = [[30.0, 60.0], [40.0, 100.0]]
CSV_NAME = 'Model[CS_INT EN16798[CA_3[CM_3[HM_0[VC_X[VO_X[MT_X[MW_X[AT_0.1[NS_X[Seville.csv'


def _outputs(building, ems_suffixes):
    """The columns of the CSV file: the EMS outputs of each target, and the outputs of each zone and instance."""
    columns = {'Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)': [10.0, 11.0]}
    for target, suffix, values in zip(resolve_targets(building), ems_suffixes, ZONE_VALUES):
        # The test data have the names of accim
        assert target.ems_suffix == suffix
        zone = target.zone_name.upper()
        columns.update({
            f'EMS:Comfortable Hours_No Applicability_{suffix} [H](Hourly)': values['comfortable'],
            f'EMS:Zone Floor Area_{suffix} [m2](Hourly)': [values['area']] * 2,
            f'EMS:Zone Air Volume_{suffix} [m3](Hourly)': [values['volume']] * 2,
            f'{zone}:Zone Operative Temperature [C](Hourly)': values['temperature'],
            f'{target.sensor_key.upper()}:Zone Thermal Comfort CEN 15251 Adaptive Model Running Average Outdoor '
            f'Air Temperature [C](Hourly)': [20.0, 21.0],
            f'{zone} VRF INDOOR UNIT DX COOLING COIL:Cooling Coil Total Cooling Rate [W](Hourly)': values['cooling'],
            f'{zone} VRF INDOOR UNIT DX HEATING COIL:Heating Coil Heating Rate [W](Hourly)': values['heating'],
            f'VRF OUTDOOR UNIT_{zone}:VRF Heat Pump Cooling Electricity Energy [J](Hourly)':
                values['cooling_electricity'],
            f'VRF OUTDOOR UNIT_{zone}:VRF Heat Pump Heating Electricity Energy [J](Hourly)':
                values['heating_electricity'],
        })
    return columns


def _table(tmp_path, monkeypatch, model, extra_columns=None, csv_name=CSV_NAME, **kwargs):
    """Run Table on a CSV file with the outputs of the model (and extra_columns)."""
    columns = _outputs(model['building'], model['ems_suffixes'])
    columns.update(extra_columns or {})
    lines = [','.join(['Date/Time', *columns])]
    for hour in range(2):
        lines.append(','.join([f' 01/01  0{hour + 1}:00:00', *(str(v[hour]) for v in columns.values())]))
    (tmp_path / csv_name).write_text('\n'.join(lines) + '\n', encoding='utf-8')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(accim.sim.accis, 'load_idf', lambda idf_path: model['building'])
    arguments = dict(
        datasets=[csv_name], source_frequency='hourly', frequency='hourly', frequency_agg_func='sum',
        standard_outputs=True, level=['block', 'building'], level_agg_func=['sum', 'mean'], level_excluded_zones=[],
        block_zone_hierarchy=model['hierarchy'], normalised_energy_units=False, energy_units_in_kwh=False,
        idf_path='model.idf',
    )
    arguments.update(kwargs)
    return Table(**arguments)


def _values(table, column):
    return table.df[column].tolist()


@OPENSTUDIO_MODELS
def test_zone_totals_of_openstudio_models(tmp_path, monkeypatch, model):
    table = _table(tmp_path, monkeypatch, model)

    assert table.occupied_zone_list == model['zone_names']
    zones = [z.Name for z in model['building'].idfobjects['ZONE']]
    for zone, demand, consumption in zip(zones, DEMAND, CONSUMPTION):
        assert _values(table, f'{zone}_Total Energy Demand (Wh) (summed)') == demand
        assert _values(table, f'{zone}_Total Energy Consumption (Wh) (summed)') == consumption


@OPENSTUDIO_MODELS
def test_block_totals_of_openstudio_models(tmp_path, monkeypatch, model):
    table = _table(tmp_path, monkeypatch, model, normalised_energy_units=True)
    block = model['block']

    # The EMS outputs of the zones get their names, as the other outputs of the zones
    for name, values in zip(model['zone_names'], ZONE_VALUES):
        assert _values(table, f'{name}_Comfortable Hours_No Applicability (h)') == values['comfortable']
        assert _values(table, f'{name}_Zone Floor Area (m2)') == [values['area']] * 2
    assert _values(table, f'{block}_Total_Comfortable Hours_No Applicability (h) (summed)') == [2.0, 1.0]
    assert _values(table, f'{block}_Total_Zone Floor Area (m2) (summed)') == [30.0, 30.0]
    assert _values(table, f'{block}_Total_Zone Air Volume (m3) (summed)') == [90.0, 90.0]
    assert _values(table, f'{block}_Total_Cooling Energy Demand (Wh/m2) (summed)') == \
        pytest.approx([300.0 / 30, 700.0 / 30])
    assert _values(table, f'{block}_Total_Total Energy Consumption (Wh/m2) (summed)') == \
        pytest.approx([70.0 / 30, 160.0 / 30])
    assert _values(table, f'{block}_Total_Total Energy Consumption (Wh/m2) (summed)') == \
        _values(table, 'Building_Total_Total Energy Consumption (Wh/m2) (summed)')


@OPENSTUDIO_MODELS
def test_openstudio_models_with_normalised_energy_units(tmp_path, monkeypatch, model):
    # The default arguments: the energy in kWh/m2
    table = _table(tmp_path, monkeypatch, model, normalised_energy_units=True, energy_units_in_kwh=True)

    zones = [z.Name for z in model['building'].idfobjects['ZONE']]
    for zone, name, demand, consumption, values in zip(zones, model['zone_names'], DEMAND, CONSUMPTION, ZONE_VALUES):
        assert _values(table, f'{zone}_Total Energy Demand (kWh/m2) (summed)') == \
            pytest.approx([v / 1000 / values['area'] for v in demand])
        assert _values(table, f'{zone}_Total Energy Consumption (kWh/m2) (summed)') == \
            pytest.approx([v / 1000 / values['area'] for v in consumption])
        # The energy of each zone is divided by the floor area of the zone too
        assert _values(table, f'{name}_Cooling Energy Demand (kWh/m2)') == \
            pytest.approx([v / 1000 / values['area'] for v in values['cooling']])
    assert _values(table, 'Building_Total_Total Energy Demand (kWh/m2) (summed)') == \
        pytest.approx([350.0 / 1000 / 30, 800.0 / 1000 / 30])


def test_zone_energy_of_designbuilder_models_is_divided_by_the_floor_area_of_the_zone(tmp_path, monkeypatch):
    table = _table(tmp_path, monkeypatch, DESIGNBUILDER, normalised_energy_units=True)

    for zone, demand, consumption, values in zip(DESIGNBUILDER['zone_names'], DEMAND, CONSUMPTION, ZONE_VALUES):
        area = values['area']
        assert _values(table, f'{zone}_Cooling Energy Demand (Wh/m2)') == \
            pytest.approx([v / area for v in values['cooling']])
        assert _values(table, f'{zone}_Heating Energy Demand (Wh/m2)') == \
            pytest.approx([v / area for v in values['heating']])
        assert _values(table, f'{zone}_Cooling Energy Consumption (Wh/m2)') == \
            pytest.approx([v / 3600 / area for v in values['cooling_electricity']])
        assert _values(table, f'{zone}_Total Energy Demand (Wh/m2) (summed)') == pytest.approx([v / area for v in demand])
        assert _values(table, f'{zone}_Total Energy Consumption (Wh/m2) (summed)') == \
            pytest.approx([v / area for v in consumption])
    # The blocks and the building, as before: their energy divided by their floor area
    assert _values(table, 'Block1_Total_Cooling Energy Demand (Wh/m2) (summed)') == \
        pytest.approx([300.0 / 30, 700.0 / 30])
    assert _values(table, 'Building_Total_Total Energy Demand (Wh/m2) (summed)') == \
        pytest.approx([350.0 / 30, 800.0 / 30])


def test_ems_outputs_of_designbuilder_models_are_named_after_their_zones(tmp_path, monkeypatch):
    table = _table(tmp_path, monkeypatch, DESIGNBUILDER)

    for zone, values in zip(DESIGNBUILDER['zone_names'], ZONE_VALUES):
        assert _values(table, f'{zone}_Comfortable Hours_No Applicability (h)') == values['comfortable']
        assert _values(table, f'{zone}_Zone Floor Area (m2)') == [values['area']] * 2
        assert _values(table, f'{zone}_Zone Air Volume (m3)') == [values['volume']] * 2
        assert _values(table, f'{zone}_Zone Operative Temperature (°C)') == values['temperature']
    assert not [c for c in table.df.columns if c.startswith('EMS:') and 'BLOCK1_ZONE' in c]
    assert _values(table, 'Block1_Total_Comfortable Hours_No Applicability (h) (summed)') == [2.0, 1.0]


def test_zones_without_spaces_with_blanks_in_their_names(tmp_path, monkeypatch):
    # As the spaces with blanks: the EMS outputs end with 'Zone_1', and Table adds the block to 'Zone 1'
    table = _table(tmp_path, monkeypatch, ZONES_WITH_BLANKS, normalised_energy_units=True)

    assert table.occupied_zone_list == ['BLOCK1:ZONE 1', 'BLOCK1:ZONE 2']
    for zone, name, demand, values in zip(['Zone 1', 'Zone 2'], ZONES_WITH_BLANKS['zone_names'], DEMAND,
                                          ZONE_VALUES):
        assert _values(table, f'{name}_Comfortable Hours_No Applicability (h)') == values['comfortable']
        assert _values(table, f'{name}_Cooling Energy Demand (Wh/m2)') == \
            pytest.approx([v / values['area'] for v in values['cooling']])
        assert _values(table, f'{zone}_Total Energy Demand (Wh/m2) (summed)') == \
            pytest.approx([v / values['area'] for v in demand])
    assert _values(table, 'BLOCK1_Total_Comfortable Hours_No Applicability (h) (summed)') == [2.0, 1.0]
    assert _values(table, 'BLOCK1_Total_Zone Floor Area (m2) (summed)') == [30.0, 30.0]
    assert _values(table, 'BLOCK1_Total_Cooling Energy Demand (Wh/m2) (summed)') == \
        pytest.approx([300.0 / 30, 700.0 / 30])


@pytest.mark.parametrize('zones', [['Block1:Zone1', 'Block1:Zone10'], ['Block1:Zone1', 'Block10:Zone1']],
                         ids=['zones', 'blocks'])
def test_names_that_contain_the_name_of_another_zone_or_block(tmp_path, monkeypatch, zones):
    model = _model_without_spaces(zones)
    table = _table(tmp_path, monkeypatch, model, normalised_energy_units=True)

    assert sorted(table.occupied_zone_list) == sorted(zones)
    assert not table.df.columns.duplicated().any()
    for zone, demand, values in zip(zones, DEMAND, ZONE_VALUES):
        area = values['area']
        assert _values(table, f'{zone}_Cooling Energy Demand (Wh/m2)') == \
            pytest.approx([v / area for v in values['cooling']])
        assert _values(table, f'{zone}_Total Energy Demand (Wh/m2) (summed)') == pytest.approx([v / area for v in demand])
        assert _values(table, f'{zone}_Comfortable Hours_No Applicability (h)') == values['comfortable']
    blocks = sorted({zone.split(':')[0] for zone in zones})
    if len(blocks) == 1:
        assert _values(table, 'Block1_Total_Cooling Energy Demand (Wh/m2) (summed)') == \
            pytest.approx([300.0 / 30, 700.0 / 30])
    else:
        # Each block has one zone
        for block, values in zip(['Block1', 'Block10'], ZONE_VALUES):
            assert _values(table, f'{block}_Total_Zone Floor Area (m2) (summed)') == [values['area']] * 2
            assert _values(table, f'{block}_Total_Cooling Energy Demand (Wh/m2) (summed)') == \
                pytest.approx([v / values['area'] for v in values['cooling']])
            assert _values(table, f'{block}_Total_Comfortable Hours_No Applicability (h) (summed)') == \
                values['comfortable']


@pytest.mark.parametrize('block', ['Block1:', ''], ids=['with their block', 'without block'])
@pytest.mark.parametrize('names', [('Office [A]', '[J]'), ('[W]', 'Store [J]'), ('Office [H]', 'Office'),
                                   ('Store (Wh)', 'W'), ('[C]', 'E'), ('NE', 'Total'), ('NO', '2')],
                         ids=' and '.join)
def test_the_letters_in_the_names_of_the_zones_are_not_units(tmp_path, monkeypatch, names, block):
    """The units of a column are in its last brackets. Until 2027-01-01, Table took those of the name of the zone for
    them: the electricity of [J] was added to that of [W], and the temperatures of [W] were divided by 1,000; the
    outputs of the setpoints based on the PMV and the optional ones kept their EMS names, without totals; and the SET
    of EnergyPlus and the setpoints of the indicators were not found, or were those of another zone. The zones E, NE,
    NO and 2 were found in the names of the outputs ('Zone', 'CEN 15251'), and Table stopped (KeyError: 'SOURCE') or
    gave two columns one name.
    """
    def table(names, **kwargs):
        zones = [f'{block}{name}' for name in names]
        model = _model_without_spaces(zones, hierarchy=None if block else {'Block1': zones})
        model['building'].idfobjects['ZONE'][0].Multiplier = 2
        # (a zone without outputs, such as a staircase)
        model['building'].idfobjects['ZONE'].append(_Obj(key='ZONE', Name='S'))
        columns = {'Whole Building:Facility Total HVAC Electricity Demand Rate [W]': 500.0,
                   'HEAT PUMP 1:VRF Heat Pump Cooling Electricity Energy [J]': 7200.0}
        for number, target in enumerate(resolve_targets(model['building']), 1):
            zone, suffix, people = target.zone_name.upper(), target.ems_suffix, target.sensor_key.upper()
            columns.update({
                f'InteriorLights:Electricity:Zone:{zone} [J]': 3600.0 * number,
                f'EMS:aPMV_{suffix} []': number / 8, f'EMS:Hours Above Upper Limit_{suffix} [H]': number / 4,
                f'PMV_H_SP_{suffix.upper()}:Schedule Value []': -number / 2,
                f'EMS:Occupied Hours_{suffix} [H]': number / 2,
                f'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance_{suffix} [C]': 25.0 + number,
                f'EMS:Adaptive Heating Setpoint Temperature_No Tolerance_{suffix} [C]': 20.0 + number,
                f'{people}:Zone Thermal Comfort Pierce Model Standard Effective Temperature [C]': 23.0 + number,
                f'{zone} VRF INDOOR UNIT DX COOLING COIL:Cooling Coil Runtime Fraction []': number / 3,
                f'VRF OUTDOOR UNIT_{zone}:VRF Heat Pump Runtime Fraction []': number / 5})
        return _table(tmp_path, monkeypatch, model,
                      {f'{name}(Hourly)': [value, 1.5 * value] for name, value in columns.items()},
                      long_term_indicators=True, indoor_adaptation_indicators=True, **kwargs)

    for options in (dict(normalised_energy_units=True, energy_units_in_kwh=True),
                    dict(rename_cols=False, standard_outputs=False)):
        expected, found = table(('North', 'South'), **options), table(names, **options)
        assert expected.df.filter(regex='Building_Total_Total Energy Consumption').notna().to_numpy().sum() == 4
        for name in ('df', 'long_term_indicators', 'indoor_adaptation_indicators'):
            pd.testing.assert_frame_equal(getattr(found, name), getattr(expected, name).rename(
                columns=lambda column: column.replace('NORTH', names[0].upper()).replace('North', names[0])
                .replace('SOUTH', names[1].upper()).replace('South', names[1])))


@pytest.mark.parametrize('column, zone', [
    ('NO:Zone Operative Temperature [C](Hourly)', 'NO'),
    ('People Zone 10:Zone Thermal Comfort Fanger Model PMV [](Hourly)', 'Zone 10'),
    ('AIR NORTH WALL:Surface Inside Face Temperature [C](Hourly)', 'Air'),
    ('EMS:Comfortable Hours_No Applicability_SO [H](Hourly)', 'SO'),
    ('EMS:Zone Floor Area_E [m2](Hourly)', 'E'),
    ('EMS:Comfort Temperature_Zone 1_People [C](Hourly)', 'Zone 1'),
    ('EMS:Adaptive Cooling Setpoint Temperature_No Tolerance [C](Hourly)', None),
    ('EMS:Hours of Zone 1 [H](Hourly)', 'Zone 1'),
    ('EMS:Hours of the stairs [H](Hourly)', None),
    ('InteriorLights:Electricity:Zone:SO [J](Hourly)', 'SO'),
    ('Lights of Zone 1 [J](Hourly)', 'Zone 1'),
    ('Lights of the stairs [J](Hourly)', None),
    ('Environment:Site Outdoor Air Drybulb Temperature [C](Hourly)', None),
    ('Whole Building:Facility Total HVAC Electricity Demand Rate [W](Hourly)', None),
    ('South Heat Pump:VRF Heat Pump Cooling Electricity Energy [J](Hourly)', None),
])
def test_the_zone_of_a_column(column, zone):
    zones = ['E', 'NO', 'SO', 'Air', 'Building', 'Zone', 'Zone 1', 'Zone 10']
    assert _longest_name_in(column, zones) == _longest_name_in(column.upper(), zones) == zone


@pytest.mark.parametrize('blocks', [False, True], ids=['block_zone_hierarchy', 'blocks in the names'])
@pytest.mark.parametrize('zones', [('A:B', 'B:N'), ('S:NO', 'S:SO')], ids=' and '.join)
def test_blocks_called_with_a_letter(tmp_path, monkeypatch, zones, blocks):
    """Until 2027-01-01, the name of a zone with '_' was replaced wherever it was: A_B in the 'AREA_B:N' of another
    zone, which had no floor area then, and S_NO in 'HOURS_NO APPLICABILITY'."""
    hierarchy = {}
    for block, zone in (name.split(':') for name in zones):
        hierarchy.setdefault(block, []).append(zone)
    model = _model_without_spaces(zones) if blocks else _model_without_spaces(
        [zone for names in hierarchy.values() for zone in names], hierarchy)
    df = _table(tmp_path, monkeypatch, model, normalised_energy_units=True).df
    for zone, values, demand in zip(zones, ZONE_VALUES, DEMAND):
        assert df[f'{zone}_Zone Floor Area (m2)'].tolist() == [values['area']] * 2
        assert df[f'{zone}_Comfortable Hours_No Applicability (h)'].tolist() == values['comfortable']
        per_m2 = df[f'{zone}_Cooling Energy Demand (Wh/m2)'] + df[f'{zone}_Heating Energy Demand (Wh/m2)']
        assert (per_m2 * values['area']).tolist() == pytest.approx(demand)


def test_the_names_of_other_objects_stay(tmp_path, monkeypatch):
    wall = 'BLOCK1_ZONE1_WALL:SURFACE INSIDE FACE TEMPERATURE [C](HOURLY)'
    assert _values(_table(tmp_path, monkeypatch, DESIGNBUILDER, {wall: [20.0, 21.0]}, standard_outputs=False),
                   wall) == [20.0, 21.0]


def test_excluded_zone_whose_name_is_part_of_the_name_of_another_zone(tmp_path, monkeypatch):
    model = _model_without_spaces(['Block1:Zone1', 'Block1:Zone10'])
    table = _table(tmp_path, monkeypatch, model, level_excluded_zones=['Block1:Zone1'])

    # Only the outputs of Block1:Zone10 (the second zone) are added up
    assert _values(table, 'Building_Total_Cooling Energy Demand (Wh) (summed)') == ZONE_VALUES[1]['cooling']
    assert _values(table, 'Block1_Total_Comfortable Hours_No Applicability (h) (summed)') == \
        ZONE_VALUES[1]['comfortable']


def test_block_means_leave_out_the_excluded_zones(tmp_path, monkeypatch):
    # Found on 2026-11-01: the block means also averaged the columns of the excluded zones, which the block sums and
    # the building sums and means left out
    table = _table(tmp_path, monkeypatch, DESIGNBUILDER, level_excluded_zones=['Block1:Zone1'])

    # Only the outputs of Block1:Zone2 (the second zone)
    second = ZONE_VALUES[1]
    for level in ('Block1', 'Building'):
        assert _values(table, f'{level}_Total_Zone Operative Temperature (°C) (mean)') == second['temperature']
        assert _values(table, f'{level}_Total_Comfortable Hours_No Applicability (h) (mean)') == second['comfortable']
        assert _values(table, f'{level}_Total_Cooling Energy Demand (Wh) (mean)') == second['cooling']


def test_totals_of_the_hours_add_up_only_the_comfortable_hours_of_the_zones(tmp_path, monkeypatch):
    # Found on 2026-11-01: the block and building totals of 'Comfortable Hours_No Applicability' also added up the
    # occupied comfortable hours of the zones ('Occupied Comfortable Hours_No Applicability_<zone>', whose name
    # contains it), and the totals of the outputs that add_building_averages averages also added up their building averages
    extra = {}
    for suffix in DESIGNBUILDER['ems_suffixes']:
        extra[f'EMS:Occupied Comfortable Hours_No Applicability_{suffix} [H](Hourly)'] = [1.0, 1.0]
        extra[f'EMS:Occupied Hours_{suffix} [H](Hourly)'] = [1.0, 1.0]
    extra['EMS:Comfortable Hours_No Applicability_Building_Average [H](Hourly)'] = [1.0, 0.5]
    extra['EMS:Zone Operative Temperature_Building_Average [C](Hourly)'] = [100.0, 100.0]

    table = _table(tmp_path, monkeypatch, DESIGNBUILDER, extra_columns=extra)

    assert _values(table, 'Block1_Total_Comfortable Hours_No Applicability (h) (summed)') == [2.0, 1.0]
    assert _values(table, 'Building_Total_Comfortable Hours_No Applicability (h) (summed)') == [2.0, 1.0]
    assert _values(table, 'Building_Total_Comfortable Hours_No Applicability (h) (mean)') == [1.0, 0.5]
    assert _values(table, 'Building_Total_Zone Operative Temperature (°C) (mean)') == [26.0, 27.0]


def test_table_without_idf_path_explains_that_it_needs_it(tmp_path, monkeypatch):
    # Before, get_building(None) failed with "AttributeError: 'dict' object has no attribute 'idfobjects'"
    model = _model_without_spaces(['Block1:Zone1', 'Block1:Zone2'])

    with pytest.raises(ValueError, match='Table needs idf_path'):
        _table(tmp_path, monkeypatch, model, idf_path=None)


def test_table_that_keeps_the_names_of_the_outputs(tmp_path, monkeypatch):
    # Before, Table(rename_cols=False) stopped with KeyError: 'Model', because the columns of accim (the parts of the
    # names of the simulations, and the date) kept the capitals in which Table reads the CSV files
    table = _table(tmp_path, monkeypatch, DESIGNBUILDER, rename_cols=False)

    assert list(table.df.columns[:13]) == ['Source', 'Model', 'ComfStand', 'CAT', 'ComfMod', 'HVACmode', 'VentCtrl',
                                           'VSToffset', 'MinOToffset', 'MaxWindSpeed', 'ASTtol', 'NameSuffix', 'EPW']
    # The outputs of EnergyPlus keep their names (in the capitals in which Table reads them)
    zone_cooling = 'BLOCK1:ZONE1 VRF INDOOR UNIT DX COOLING COIL:COOLING COIL TOTAL COOLING RATE (Wh)(HOURLY)'
    assert zone_cooling in table.df
    table.format_table(type_of_table='energy demand')
    assert zone_cooling in table.val_cols and 'Building_Total_Total Energy Demand (Wh) (summed)' in table.val_cols
    assert len(table.val_cols) == 18 and not [c for c in table.val_cols if 'ELECTRICITY' in c.upper()]
    table.format_table(type_of_table='comfort hours')
    assert {'EMS:COMFORTABLE HOURS_NO APPLICABILITY_BLOCK1:ZONE1 [H](HOURLY)',
            'Building_Total_Comfortable Hours_No Applicability (h) (summed)'} <= set(table.val_cols)
    assert all('COMFORTABLE HOURS_NO APPLICABILITY' in c.upper() for c in table.val_cols)
    with pytest.raises(ValueError, match="type_of_table='temperature' takes the renamed columns"):
        table.format_table(type_of_table='temperature')


@pytest.mark.parametrize('standard, mode, expected', [
    ('INT EN16798', 3, ['EN16798-1']), ('INT ASHRAE55', 3, ['ASHRAE 55']),
    # IMAC R 30DRM uses the prevailing mean outdoor temperature (the mean of 30 days) with every comfort mode since
    # the decisions of 2026-11-12 (before, the running mean of EN 16798-1 with the comfort modes 1 to 3)
    ('IND IMAC R 30DRM', 0, ['ASHRAE 55']), ('IND IMAC R 30DRM', 3, ['ASHRAE 55']),
    # IMAC R 7DRM with the comfort mode 0: the line of the Indian building code, with the mean of 30 days
    ('IND IMAC R 7DRM', 0, ['ASHRAE 55']),
])
def test_the_temperature_table_takes_the_running_mean_that_the_setpoints_use(tmp_path, monkeypatch, standard, mode,
                                                                             expected):
    # Found on 2026-10-31: it took the first running mean outdoor temperature column, that of ASHRAE 55 for the models
    # of EN 16798-1 in the CSV files of EnergyPlus
    ashrae = {f'{target.sensor_key.upper()}:Zone Thermal Comfort ASHRAE 55 Adaptive Model Running Average Outdoor Air '
              f'Temperature [C](Hourly)': [18.0, 18.5] for target in resolve_targets(DESIGNBUILDER['building'])}
    csv_name = CSV_NAME.replace('CS_INT EN16798', f'CS_{standard}').replace('CM_3', f'CM_{mode}')
    table = _table(tmp_path, monkeypatch, DESIGNBUILDER, extra_columns=ashrae, csv_name=csv_name)
    # The column of the other running mean first, whatever the order of the CSV file
    other = [c for c in table.df_backup.columns if 'Running mean outdoor temperature' in c and expected[0] not in c]
    assert other
    table.df_backup = table.df_backup[other + [c for c in table.df_backup.columns if c not in other]]

    table.format_table(type_of_table='temperature')

    assert [c for c in table.val_cols if 'Running mean outdoor temperature' in c] == [
        f'Block1:Zone1_{expected[0]} Running mean outdoor temperature (°C)']


def test_the_running_means_that_the_setpoints_use():
    from accim.data.postprocessing.main import _running_mean_outputs

    assert _running_mean_outputs(['CS_INT EN16798', 'CS_INT ASHRAE55'], ['CM_3', 'CM_2']) == ['EN16798-1', 'ASHRAE 55']
    # Static setpoints, and the setpoints of PMV
    assert _running_mean_outputs(['CS_ESP CTE', 'CS_INT EN16798', 'CS_PMV'], ['CM_X', 'CM_0', 'CM_X']) == []
    # The comfort standards whose outdoor metric the EMS calculates (AUS DeDear since 2026-12-29); its static setpoints
    # depend on the hour, and those of BRA Rupp on the season of PMOT
    assert _running_mean_outputs(['CS_AUS DeDear'], ['CM_1.1']) == ['Tout_metric']
    assert _running_mean_outputs(['CS_AUS DeDear', 'CS_BRA Rupp NV'], ['CM_0.1', 'CM_0']) == ['ASHRAE 55']
    assert _running_mean_outputs(['CS_JPN Rijal'], ['CM_3']) == ['EN16798-1']
