"""Tests of what Table does with each output over time, and of the arguments that it did not check (review of
2026-12-29).

Table added up over time the outputs without units (the opening factor of a window, the number of occupants, a PMV) and
those with units that it did not know, such as the COP in W/W. Its arguments took any value: the tables came without the
columns asked for, and nothing was said.
"""
import csv
import re
from pathlib import Path

import pandas as pd
import pytest

from accim.data.postprocessing import simulation_csv
from accim.data.postprocessing.table_stages import (_averaged_outputs, _rename_and_merge_columns, constant_columns,
                                                    rate_columns)

from ._golden import read_golden
from .test_table_arguments import DESIGNBUILDER, _columns, _table

pytestmark = pytest.mark.filterwarnings('ignore::pandas.errors.PerformanceWarning')


# The outputs over time -----------------------------------------------------------------------------------------------

#: The values of an output in the 24 hours of a day, and what a table of the days has
A_DAY = {
    # What is not an amount: its mean
    'WINDOW 1:AFN Surface Venting Window or Door Opening Factor [](Hourly)': ([0.0] * 12 + [0.5] * 12, 0.25),
    'BLOCK1:ZONE1:Zone People Occupant Count [](Hourly)': ([0.0] * 12 + [4.0] * 12, 2),
    'VRF OUTDOOR UNIT:VRF Heat Pump Cooling COP [W/W](Hourly)': ([4.0] * 24, 4),
    'BATTERY:Electric Storage Simple Charge State [J](Hourly)': ([5.0] * 24, 5),
    'EMS:HookPMV_Block1_Zone1 [](Hourly)': ([0.5] * 24, 0.5),
    'EMS:Automatic Opening Factor_Block1_Zone1 [](Hourly)': ([0.0] * 6 + [1.0] * 18, 0.75),
    'EMS:People Occupant Count_Block1_Zone1 [](Hourly)': ([3.0] * 24, 3),
    # The counters of hours and the numbers of times: their sum
    'EMS:Occupied Hours_Block1_Zone1 [H](Hourly)': ([1.0] * 24, 24),
    'EMS:HookPMVsaturated_Block1_Zone1 [H](Hourly)': ([0.5] * 24, 12),
    'PLANT:HVAC System Solver Iteration Count [](Hourly)': ([3.0] * 24, 72),
    # An output of a program that is not of accim: neither the CSV file nor its name says what it is
    'EMS:My output [](Hourly)': ([1.0] * 24, 24),
}


def test_the_outputs_without_units_are_averaged_and_the_counters_are_added_up(tmp_path, monkeypatch):
    columns = {**{name: [values[0]] * 24 for name, values in _columns(DESIGNBUILDER).items()},
               **{name: values for name, (values, _) in A_DAY.items()}}

    table = _table(tmp_path, monkeypatch, stamps=[f' 01/01  {hour:02d}:00:00' for hour in range(1, 25)],
                   columns=columns, frequency='daily', standard_outputs=False)

    # Table writes the zones of some outputs of the EMS as in the other outputs, and names those of the hook of the PMV
    found = {column.upper().replace('_BLOCK1:ZONE1', '_BLOCK1_ZONE1'): column for column in table.df.columns}
    names = {'EMS:HookPMV_Block1_Zone1 [](Hourly)': 'Block1:Zone1_Hook_PMV',
             'EMS:HookPMVsaturated_Block1_Zone1 [H](Hourly)': 'Block1:Zone1_Hook_saturated (h)'}
    assert {name: table.df[found[names.get(name, name).upper()]].tolist() for name in A_DAY} == {
        name: [of_the_day] for name, (_, of_the_day) in A_DAY.items()}


def _outputs_of_the_ems() -> dict:
    """The outputs that the programs of accim declare in the models of the golden master, and those that these do not
    have: {(name, units): type}."""
    from accim.sim import comfort_hooks, pmv_mixed_mode
    from accim.sim.ems import custom_regimes, long_term_discomfort, mixed_mode_control

    outputs = {}
    for path in (Path(__file__).parent / 'golden_master' / 'golden').iterdir():
        text = '\n'.join(line.split('!')[0] for line in read_golden(path).decode('utf-8').splitlines())
        for found in re.finditer(r'EnergyManagementSystem:OutputVariable,([^;]*);', text, re.IGNORECASE):
            name, _, kind, _, _, units = ([field.strip() for field in found.group(1).split(',')] + [''] * 6)[:6]
            outputs[name, units] = kind.lower()
    without = [comfort_hooks._OUTPUTS, comfort_hooks._SET_OUTPUTS, comfort_hooks._SUN2026_OUTPUTS,
               comfort_hooks._PMV_HOOK_OUTPUTS, {custom_regimes.OUTPUT_PREFIX[:-1]: ''},
               *({name: units for name, (_, units) in of.items()} for of in mixed_mode_control._OUTPUTS_OF.values()),
               *({name: value[1] for name, value in of.items()}
                 for of in (pmv_mixed_mode.RULE_OUTPUTS, pmv_mixed_mode.OLDER_AIR_OUTPUTS))]
    outputs.update({(f'{name}_Block1_Zone1', units): 'averaged' for of in without for name, units in of.items()})
    outputs.update({(f'{name}_Block1_Zone1', units): 'summed'
                    for name, (_, units) in long_term_discomfort.OUTPUTS.items()})
    return outputs


def test_the_outputs_of_the_programs_of_accim_are_aggregated_as_they_are_declared():
    outputs = _outputs_of_the_ems()
    assert len(outputs) > 300 and set(outputs.values()) == {'averaged', 'summed'}

    different = set()
    for (name, units), kind in outputs.items():
        column = f'EMS:{name} [{units}](Hourly)'
        if constant_columns([column]) or rate_columns([column]):
            continue  # areas and volumes, which keep their value, and W, of which Table gives the energy
        if simulation_csv.is_averaged(column, _averaged_outputs()) != (kind == 'averaged'):
            different.add(name.partition('_')[0])
    # (the occupants of a zone were declared as something to add up over the timesteps until that day)
    assert different == set()


#: The outputs to which EnergyPlus gives, in some version, another type than that of their units: energy as an average,
#: air flows as a sum, a sum of what is already accumulated. And the number of iterations of a solver
NOT_AS_ENERGYPLUS = ('Load to Humidistat Setpoint Heat T', 'Surface Heat Transfer Energy per Area',
                     'Zone Combined Outdoor Air', 'Green Roof Cumulative', 'Window Model Solver Iteration Count')


@pytest.mark.parametrize('version', ['9.4', '9.6', '25.1', '26.2'])
def test_the_outputs_of_energyplus_are_aggregated_as_it_does(version):
    """Every output of the list of an EnergyPlus version (SetupOutputVariables.csv), with its type: added up or
    averaged over each interval. Table did otherwise with 399 of the 2,788 of EnergyPlus 25.1."""
    from accim.energyplus import default_energyplus_folder

    path = default_energyplus_folder(version) / 'SetupOutputVariables.csv'
    if not path.exists():
        pytest.skip(f'needs the list of the outputs of EnergyPlus {version}')
    units = {'None': '', 'Perc': '%', 'kgWater_kgDryAir': 'kgWater/kgDryAir', 'umol_m2s': 'umol/m2-s',
             'kg_m2s': 'kg/m2-s', 'W_m2K': 'W/m2-K', 'W_m2C': 'W/m2-C', 'J_kgK': 'J/kg-K', 'W_mK': 'W/m-K',
             'Btu_h_W': 'Btu/h-W'}
    types = {'Sum': False, 'Summed': False, 'NonState': False, 'Average': True, 'State': True}
    averaged = {}
    with open(path, newline='', encoding='utf-8', errors='replace') as file:
        for row in csv.reader(file):
            # The number of columns changes with the version: the name is before the unit, and the type after it
            cells = [cell.strip().strip('"') for cell in row]
            unit = next((n for n, cell in enumerate(cells) if re.fullmatch(r'(?:\w+::)*Units?::\w+', cell)), None)
            stores = [types[last] for cell in cells for last in [cell.rpartition('::')[2]] if last in types]
            if unit is None or not stores:
                continue
            name = next(cell for cell in reversed(cells[:unit]) if cell)
            symbol = cells[unit].rpartition('::')[2]
            if '(' not in name:
                averaged[f'KEY:{name} [{units.get(symbol, symbol.replace("_", "/"))}](Hourly)'] = stores[0]
    assert len(averaged) > 2500

    rates = set(rate_columns(averaged))  # in W: Table gives their energy
    names = _averaged_outputs()
    assert [column for column, expected in averaged.items()
            if column not in rates and simulation_csv.is_averaged(column, names) != expected
            and not any(words in column for words in NOT_AS_ENERGYPLUS)] == []


def test_the_outputs_of_the_occupants_of_a_zone_are_merged_as_what_they_are():
    """Two groups of occupants of a zone: the operative temperature of the zone was the sum of both, 52 °C."""
    values = {'Zone Thermal Comfort Operative Temperature [C]': (25., 27., 26.),
              'Zone Thermal Comfort Clothing Value [clo]': (0.5, 1.0, 0.75),
              'Zone Thermal Comfort Fanger Model PMV []': (0., 1., 0.5),
              'People Occupant Count []': (2., 3., 5.),
              'People Total Heating Rate [W]': (100., 200., 300.),
              'People Radiant Heating Energy [J]': (1., 2., 3.)}
    df = pd.DataFrame({f'{group}:{output}(HOURLY)'.upper(): [both[n]] for output, both in values.items()
                       for n, group in enumerate(('Space1 People', 'Space2 People'))})

    merged = _rename_and_merge_columns(df, {name: 'BLOCK1:ZONE1' + name[len('Space1 People'):] for name in df.columns})

    assert merged.iloc[0].to_dict() == {f'BLOCK1:ZONE1:{output}(HOURLY)'.upper(): both[2]
                                        for output, both in values.items()}


# The arguments -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('arguments, message', [
    ({'level': ['floor']}, r"\['floor'\] are not valid level. Valid values: \['block', 'building'\]"),
    ({'level': 'floor'}, r"\['floor'\] are not valid level."),
    ({'level_agg_func': ['sum', 'max']}, r"\['max'\] are not valid level_agg_func. Valid values: \['sum', 'mean'\]"),
    ({'normalised_energy_units': 'foo'}, "normalised_energy_units must be True or False, not 'foo'"),
    ({'normalised_energy_units': 2}, 'normalised_energy_units must be True or False, not 2'),
    ({'energy_units_in_kwh': 'foo'}, "energy_units_in_kwh must be True or False, not 'foo'"),
    ({'rename_cols': 'foo'}, "rename_cols must be True or False, not 'foo'"),
    ({'standard_outputs': 'foo'}, "standard_outputs must be True or False, not 'foo'"),
])
def test_table_refuses_the_values_that_it_does_not_know(tmp_path, monkeypatch, arguments, message):
    with pytest.raises(ValueError, match=message):
        _table(tmp_path, monkeypatch, **arguments)


@pytest.mark.parametrize('arguments, same_as', [
    ({'level': ['blocks', 'by building']}, {}),  # words with a valid one in them, which have always worked
    ({'level': 'building'}, {'level': ['building']}),  # a text: it was read letter by letter, and gave no level
    ({'level': None}, {'level': []}),
    ({'normalised_energy_units': 0}, {'normalised_energy_units': False}),
    ({'normalised_energy_units': None}, {'normalised_energy_units': False}),
    ({'normalised_energy_units': 'False'}, {'normalised_energy_units': False}),  # any text was True
])
def test_table_takes_the_other_ways_to_write_its_arguments(tmp_path, monkeypatch, arguments, same_as):
    pd.testing.assert_frame_equal(_table(tmp_path, monkeypatch, **arguments).df,
                                  _table(tmp_path, monkeypatch, **same_as).df)


@pytest.mark.parametrize('type_of_table', ['foo', 'Comfort Hours', None])
def test_format_table_refuses_the_types_that_it_does_not_know(tmp_path, monkeypatch, type_of_table):
    """The table was left with the columns of the names of the simulations only."""
    table = _table(tmp_path, monkeypatch)
    before = list(table.df.columns)

    with pytest.raises(ValueError, match=r"is not a valid type_of_table. Valid values: \['all', 'energy demand', "
                                         r"'comfort hours', 'temperature', 'custom'\]"):
        table.format_table(type_of_table=type_of_table)

    assert list(table.df.columns) == before


@pytest.mark.parametrize('arguments, message', [
    ({'reshaping': 'foo'}, r"'foo' is not a valid reshaping. Valid values: \['pivot', 'unstack', 'stack', "
                           r"'multiindex'\]"),
    ({'reshaping': None}, 'None is not a valid reshaping'),
    ({'reshaping': 'unstack', 'comparison_cols': ['ratio']}, r"\['ratio'\] are not valid comparison_cols"),
    ({'reshaping': 'unstack', 'comparison_mode': ['baseline']}, r"\['baseline'\] are not valid comparison_mode"),
])
def test_wrangled_table_refuses_the_values_that_it_does_not_know(tmp_path, monkeypatch, arguments, message):
    """It ended without a table and without a message."""
    table = _table(tmp_path, monkeypatch)
    table.format_table(type_of_table='comfort hours')

    with pytest.raises(ValueError, match=message):
        table.wrangled_table(vars_to_gather=['ComfMod'], **arguments)
