# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The stages in which :class:`accim.data.postprocessing.main.Table` turns the rows of the simulations into its
table: the zones of the model and the columns named after them, the totals of each zone, the values of the blocks
and of the building, the units of the energy, the columns of the simulations and of the dates, and the names of the
outputs. Each stage takes the table and returns it; :mod:`accim.data.postprocessing.simulation_csv` reads the rows.
"""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Union

import pandas as pd

from accim.data.postprocessing import indoor_adaptation, optional_output_columns, pmv_index_columns, simulation_csv
from accim.sim.hvac.thermostats import is_idle_thermostat


# The outputs that Table averages over time, and over the occupant instances of a zone, by their names; the others, by
# their units (simulation_csv.is_averaged)
_AVERAGED_OUTPUTS = [
    'Environment:Site Outdoor Air Drybulb Temperature',
    'Environment:Site Wind Speed',
    'Environment:Site Outdoor Air Relative Humidity',
    'EMS:Comfort Temperature',
    'EMS:Adaptive Cooling Setpoint Temperature',
    'EMS:Adaptive Heating Setpoint Temperature',
    'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance',
    'EMS:Adaptive Heating Setpoint Temperature_No Tolerance',
    'EMS:Ventilation Setpoint Temperature',
    'EMS:Minimum Outdoor Temperature for ventilation',
    # The other outputs of the EMS of accim without units (those of pmv_index_columns and optional_output_columns are
    # added below): nothing in the CSV file says that they are not amounts
    'EMS:People Occupant Count_',
    'EMS:Multiplier for Ventilation Opening Factor',
    'EMS:Automatic Opening Factor_',
    'EMS:Window Decision_',
    'EMS:z_test_',
    # 'Zone Thermostat Operative Temperature',
    # 'Zone Operative Temperature',
    'Zone Operative Temperature',
    'Zone Thermal Comfort CEN 15251 Adaptive Model Running Average Outdoor Air Temperature',
    'Zone Thermal Comfort ASHRAE 55 Adaptive Model Running Average Outdoor Air Temperature',
    'Zone Thermal Comfort Fanger Model PMV',
    'Zone Thermal Comfort Fanger Model PPD',
    # The SET of the Pierce model and the cooling effect of ASHRAE 55 (see indoor_adaptation.ENERGYPLUS_OUTPUTS)
    *indoor_adaptation.ENERGYPLUS_OUTPUTS,
]


def _averaged_outputs() -> list:
    """The outputs that Table averages over time, and over the occupant instances of a zone: those above (with the
    outputs of the thermal comfort models of :func:`accim.sim.people.add_thermal_comfort_outputs`, see
    :data:`accim.data.postprocessing.indoor_adaptation.ENERGYPLUS_OUTPUTS`), those of the setpoints based on the PMV
    but their hour counters (see :mod:`accim.data.postprocessing.pmv_index_columns`), and the optional outputs of the
    ACCIS but the hours and degree hours, such as the outdoor metric of the custom model and the outputs of the ATHB
    (see :mod:`accim.data.postprocessing.optional_output_columns`)."""
    return (_AVERAGED_OUTPUTS + list(pmv_index_columns.averaged_outputs())
            + list(optional_output_columns.averaged_outputs()))


#: The pattern of a whole word: without a letter or a digit beside it
_WORD = r'(?<![^\W_])%s(?![^\W_])'


def _places_of_zones(column: str) -> List[Tuple[str, str, int]]:
    """Where the name of a column may have that of its zone, in the order in which to look for it. The name of its
    output is not one of those places: it may have the same word, or the same letters (a zone can be called 'Air', or
    'NE', which is in 'Zone').

    - 'EMS:Comfort Temperature_North': the end, after a '_' (the name of a People object may follow).
    - 'InteriorLights:Electricity:Zone:North' (a meter): the end, after a ':'.
    - 'North VRF Coil:Cooling Coil Total Cooling Rate': the key, before the last ':'.
    - The other names, those that the model gives to its own outputs of the EMS and to its meters: any whole word.

    :return: For each place, the name of the column until its end; the pattern of what is there, with '%s' for the name
        of the zone; and the characters that this must have ('NO' is a word of 'Hours_No Applicability').
    """
    name = simulation_csv.split_units(column)[0]
    key = name.rpartition(':')[0]
    if key.upper() in ('ENVIRONMENT', 'WHOLE BUILDING'):
        return []
    if name.upper().startswith('EMS:'):
        return [(name, '(?<=_)%s(?=_|$)', 1), (name, _WORD, 3)]
    return [(name, '(?<=:)%s$', 1), (key, '%s', 1)] if key else [(name, _WORD, 3)]


def _pattern_of_name(name: str) -> str:
    """The pattern of the name of a zone. That of one or two letters is a whole word ('NE' is not in 'STONE ROOM')."""
    return _WORD % name if len(name) <= 2 and name.isalpha() else re.escape(name)


def _longest_name_in(column: str, names) -> Union[str, None]:
    """
    The zone of a column: the longest of the names of the zones that it has in its place (:func:`_places_of_zones`),
    ignoring the case, or None. The longest, because a column of 'Block1:Zone10' also has the name of 'Block1:Zone1'.
    """
    for text, place, characters in _places_of_zones(column):
        found = [name for name in names if name and len(name) >= characters and name.upper() in text.upper()
                 and re.search(place % _pattern_of_name(name), text, re.IGNORECASE)]
        if found:
            return max(found, key=len)
    return None


def _replace_names(columns, replacements: dict, names=()) -> list:
    """
    Replace the names of the zones in the columns, where they are (:func:`_places_of_zones`), in one pass, ignoring the
    case: at each position, the longest of the keys of replacements and of the other names that is there is taken, and
    only the keys are replaced, so a name is not replaced within a longer one ('Zone 1' within 'Zone 10'), nor twice.
    """
    targets = {name.upper(): value for name, value in replacements.items() if name}
    alternatives = sorted(set(targets) | {name.upper() for name in names if name}, key=len, reverse=True)

    def replaced(column):
        for text, place, characters in _places_of_zones(column):
            patterns = [_pattern_of_name(name) for name in alternatives if len(name) >= characters]
            if patterns:
                new, times = re.subn(place % f"(?:{'|'.join(patterns)})", lambda match: targets.get(
                    match.group(0).upper(), match.group(0)), text, flags=re.IGNORECASE)
                if times:
                    return new + column[len(text):]
        return column

    return [replaced(column) for column in columns] if targets else list(columns)


def _occupied_zones(building, columns: list, spacelists: bool):
    """
    Find the occupied zones of a model and the names Table gives them, from the targets of the EMS of accim
    (one per occupied zone, see accim.sim.targets.resolve_targets), and the columns of the outputs of
    the occupants and of the EMS outputs to rename, so that Table finds them with the name of their zone.

    A zone is named after its space if it has one occupant instance, placed through a SpaceList named like the
    Space Type of the space (the conventions of OpenStudio, only in models with SpaceLists), and after the zone
    otherwise, like the EMS objects of a zone with several instances. Table attributes the outputs keyed by the
    names of the instances to the zone whose name they contain, so these columns are renamed after their zone:
    - the outputs of the instances of a zone with several instances, which get the same name;
    - in models with Space objects, the outputs of a zone with one instance whose names contain the name of
      another zone, such as those of the instance 'Space 2 People Block1:Zone1' of Block1:Zone2.
    The EMS outputs (and schedules) of each zone end with the suffix of its target, which is the name of the
    zone, or '<Space>_<People>', with the characters that EMS names cannot have (such as ':' and blanks)
    replaced by '_' ('Block1_Zone1'). The suffix becomes the name of the zone in Table ('BLOCK1:ZONE1'), except
    for the zones named after their spaces whose suffix is '<Space>_<People>', where only the name of the space
    is given back ('Space_1_Occupants' becomes 'SPACE 1_OCCUPANTS', and 'Floor_1_Residential_Living_Occupants'
    does not change).

    :param building: The model, read with eppy (:func:`accim.sim.accis.load_idf`).
    :param columns: The names of the columns, in uppercase.
    :param spacelists: True if the model has SpaceLists.
    :return: A dictionary {name of the zone in uppercase: name of the zone in Table}, in the order Table
        renames the zones after their spaces, and a dictionary {column: new name of the column}.
    """
    import warnings
    from accim.sim.targets import resolve_targets, sanitize_ems_name as _sanitize_ems_name
    from accim.utils.people import get_energyplus_spaces, get_people_instances, get_people_objects

    with warnings.catch_warnings():
        # The warning about remainder spaces is for addAccis
        warnings.simplefilter('ignore')
        targets = [target.as_dict() for target in resolve_targets(building)]
    instances = {i['name'].upper(): i for i in get_people_instances(building)}
    zones = get_energyplus_spaces(building)
    spaces = list(building.idfobjects['SPACE']) if spacelists else []
    space_index = {str(s.Name).strip().upper(): n for n, s in enumerate(spaces)}
    people = get_people_objects(building)

    names = {}
    order = {}
    named_after_spaces = set()
    for target in targets:
        zone = target['zone_name'].upper()
        names[zone] = zones[zone]['zone'] if zone in zones else target['zone_name']
        instance = instances.get(target['instance_keys'][0].upper())
        if (len(target['instance_keys']) == 1 and instance is not None and instance['assignment'] == 'SpaceList'
                and instance['space'].upper() in space_index):
            space = spaces[space_index[instance['space'].upper()]]
            if str(space.Space_Type).strip().upper() == instance['container'].upper():
                names[zone] = str(space.Name).strip()
                named_after_spaces.add(zone)
                # The zones are renamed after their spaces as before: in the order of the People objects, and
                # of the Space objects for each of them
                people_index = next((n for n, p in enumerate(people) if p is instance['object']), len(people))
                order[zone] = (people_index, space_index[instance['space'].upper()])
    names = dict(sorted(names.items(), key=lambda item: order.get(item[0], (len(people), len(spaces)))))

    has_spaces = any(zone['explicit'] for zone in zones.values())
    new_keys = {}
    new_suffixes = {}
    for target in targets:
        zone = target['zone_name'].upper()
        name = names[zone].upper()
        keys = [k.upper() for k in target['instance_keys']]
        suffix = target['ems_suffix'].upper()
        others = [z for z in zones if z != zone]
        ambiguous = (len(keys) == 1 and has_spaces
                     and any(o in keys[0] or _sanitize_ems_name(o) in suffix for o in others))
        if len(keys) > 1 or ambiguous:
            for key in keys:
                new_keys[key] = name
        if zone in named_after_spaces and not ambiguous:
            sanitized = _sanitize_ems_name(names[zone]).upper()
            if sanitized != name and suffix.startswith(sanitized + '_'):
                new_suffixes[suffix] = name + suffix[len(sanitized):]
        elif suffix != name:
            new_suffixes[suffix] = name

    def longest(candidates, matches):
        found = [c for c in candidates if matches(c)]
        return max(found, key=len) if found else None

    renamed = {}
    suffixes = [t['ems_suffix'].upper() for t in targets]
    # The outputs of the metabolic correction of the ePMV are of each People object ('EMS:<Output>_<People>'): those of
    # the People objects of one zone get the suffix of the zone, and so its name
    people_suffixes = pmv_index_columns.metabolic_correction_suffixes(targets)
    metabolic_columns = pmv_index_columns.metabolic_correction_columns()
    for column in columns:
        key = longest(instances, lambda k: column.startswith(k + ':'))
        if key is not None:
            if key in new_keys:
                renamed[column] = new_keys[key] + column[len(key):]
            continue
        # EMS outputs ('EMS:<Output>_<suffix> [unit](frequency)') and schedules ('<name>_<suffix>:Schedule Value')
        head = simulation_csv.split_units(column)[0]
        prefix = next((p for p in metabolic_columns if head.startswith(p)), None)
        if prefix is not None and head[len(prefix):] in people_suffixes:
            suffix = people_suffixes[head[len(prefix):]]
            renamed[column] = prefix + new_suffixes.get(suffix, suffix) + column[len(head):]
            continue
        if head.endswith(':SCHEDULE VALUE'):
            head = head[:-len(':SCHEDULE VALUE')]
        suffix = longest(suffixes, lambda s: head.endswith('_' + s))
        if suffix is not None and suffix in new_suffixes:
            start = len(head) - len(suffix)
            renamed[column] = column[:start] + new_suffixes[suffix] + column[start + len(suffix):]
    return names, renamed


def _rename_and_merge_columns(df, renamed: dict):
    """
    Rename the columns of df, and merge those that get the same name: their mean for the outputs that Table
    averages over time (:func:`simulation_csv.is_averaged`) but the number of occupants, and their sum for the others.
    """
    import pandas as pd

    df = df.rename(columns=renamed)
    for name in df.columns[df.columns.duplicated()].unique():
        position = list(df.columns).index(name)
        same = df.loc[:, df.columns == name].apply(pd.to_numeric, errors='coerce')
        if simulation_csv.is_averaged(name, _averaged_outputs()) and 'OCCUPANT COUNT' not in name.upper():
            merged = same.mean(axis=1)
        else:
            merged = same.sum(axis=1, min_count=1)
        df = df.loc[:, df.columns != name]
        df.insert(position, name, merged)
    return df


def _varies(column) -> bool:
    """
    Whether a variable of Table (a column such as ComfMod or EPW_City_or_subcountry) changes in the rows: it has more
    than one value, and not only one value and the value accim gives the arguments that do not apply ('VC_X'), as
    wrangled_table considers with reshaping='unstack'.
    """
    values = [str(value) for value in column.unique()]
    return len(values) > 2 or (len(values) == 2 and not any('_X' in value for value in values))


# The hour counters of the ACCIS and the outputs of the thermal comfort models whose names contain the name of another
# one, and the suffix of the building averages of add_building_averages, which are not outputs of a zone
_LONGER_OUTPUTS = ('Occupied Comfortable Hours_No Applicability', 'Occupied Discomfortable Hours_No Applicability',
                   *(output for output in indoor_adaptation.ENERGYPLUS_OUTPUTS
                     if any(other != output and other in output for other in indoor_adaptation.ENERGYPLUS_OUTPUTS)))
_BUILDING_AVERAGE = '_BUILDING_AVERAGE'
#: The columns of Table with the parts of the dates, which are text ('01'), also in the CSV files of
#: gen_csv_concatenated
DATE_PART_COLUMNS = ('Month/Day', 'Month', 'Day', 'Hour', 'Minute', 'Second')
def _of_output(column: str, output: str) -> bool:
    """
    Whether Table adds a column up in the block and building totals of an output: the column contains the name of
    the output, but not as part of the name of a longer output ('Occupied Comfortable Hours_No Applicability' is not
    'Comfortable Hours_No Applicability'), and it is not a building average of add_building_averages.
    """
    column, output = column.upper(), output.upper()
    if output not in column or _BUILDING_AVERAGE in column:
        return False
    longer = [name.upper() for name in _LONGER_OUTPUTS if output in name.upper() and name.upper() != output]
    return not any(name in column for name in longer)


def _add_zone_output_levels(df, index_columns: dict, level: list, level_agg_func: list, block_list: list, in_block,
                            excluded, multiplier=lambda column: 1):
    """
    Add the block and building values of the outputs of the zones of the setpoints based on the PMV and of the optional
    outputs of the ACCIS, as Table does for its other outputs: their sum (``<block>_Total_<name> (summed)_pymod``,
    ``Building_Total_<name> (summed)_pymod``) and their mean (``... (mean)_pymod``) over the zones of each block and of
    the building, with ``level`` and ``level_agg_func``, but the excluded zones.

    :param df: The table.
    :param index_columns: The columns of these outputs (see :func:`pmv_index_columns.zone_columns` and
        :func:`optional_output_columns.zone_columns`).
    :param in_block: Whether a column is of a block, ``in_block(column, block)``.
    :param excluded: Whether a column is of an excluded zone, ``excluded(column)``.
    :param multiplier: The times that the zone of a column counts, ``multiplier(column)``.
    :return: The table with the new columns.
    """
    import pandas as pd

    columns_by_name = {}
    for column, (_, name, levels) in index_columns.items():
        if levels and not excluded(column):
            columns_by_name.setdefault(name, []).append(column)
    groups = []
    if any('block' in i for i in level):
        groups.extend((block, lambda column, block=block: in_block(column, block)) for block in block_list)
    if any('building' in i for i in level):
        groups.append(('Building', lambda column: True))
    new_columns = {}
    for name, columns in columns_by_name.items():
        for group, of_group in groups:
            group_columns = [column for column in columns if of_group(column)]
            if any('sum' in j for j in level_agg_func):
                new_columns[f'{group}_Total_{name} (summed)_pymod'] = _sum_of(df, group_columns, multiplier)
            if any('mean' in j for j in level_agg_func):
                new_columns[f'{group}_Total_{name} (mean)_pymod'] = _mean_of(df, group_columns, multiplier)
    if not new_columns:
        return df
    # At once: a column at a time would fragment the table
    return pd.concat([df, pd.DataFrame(new_columns, index=df.index)], axis=1)


# The stages of Table ---------------------------------------------------------------------------------------------

#: The columns of the fields of the names of the simulations (see :func:`simulation_csv.name_fields`).
NAME_COLUMNS = ['Model', 'ComfStand', 'CAT', 'ComfMod', 'HVACmode', 'VentCtrl', 'VSToffset', 'MinOToffset',
                'MaxWindSpeed', 'ASTtol', 'NameSuffix', 'EPW']
#: The columns of the parts of the names of the EPW files (see :func:`simulation_csv.split_epw_name`).
EPW_COLUMNS = ['EPW_Country_name', 'EPW_City_or_subcountry', 'EPW_Scenario-Year', 'EPW_Scenario', 'EPW_Year']
#: The outputs of the simulations of AddAccis that Table keeps with ``standard_outputs=True``, as parts of the names
#: of their columns (besides those of the setpoints based on the PMV, the optional outputs of the ACCIS and those of
#: the thermal comfort models).
STANDARD_OUTPUTS = [
    'Environment:Site Outdoor Air Drybulb Temperature',
    'Environment:Site Wind Speed',
    'Environment:Site Outdoor Air Relative Humidity',
    'EMS:Comfort Temperature',
    'EMS:Adaptive Cooling Setpoint Temperature',
    'EMS:Adaptive Heating Setpoint Temperature',
    'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance',
    'EMS:Adaptive Heating Setpoint Temperature_No Tolerance',
    'EMS:Ventilation Setpoint Temperature',
    'EMS:Minimum Outdoor Temperature for ventilation',
    'EMS:Comfortable Hours_No Applicability',
    'EMS:Comfortable Hours_Applicability',
    'EMS:Discomfortable Applicable Hot Hours',
    'EMS:Discomfortable Applicable Cold Hours',
    'EMS:Discomfortable Non Applicable Hot Hours',
    'EMS:Discomfortable Non Applicable Cold Hours',
    'EMS:Occupied Comfortable Hours_No Applicability',
    'EMS:Occupied Hours',
    'EMS:Ventilation Hours',
    'AFN Zone Infiltration Volume',
    'AFN Zone Infiltration Air Change Rate',
    'AFN Zone Ventilation Volume',
    'AFN Zone Ventilation Air Change Rate',
    'Zone Operative Temperature',
    'Whole Building:Facility Total HVAC Electricity Demand Rate',
    'Zone Thermal Comfort CEN 15251 Adaptive Model Running Average Outdoor Air Temperature',
    'Zone Thermal Comfort ASHRAE 55 Adaptive Model Running Average Outdoor Air Temperature',
    # The setpoint schedules of the zones, which the EMS actuates
    'AHST_Sch_',
    'ACST_Sch_',
    'VRF INDOOR UNIT DX COOLING COIL:Cooling Coil Total Cooling Rate',
    'VRF INDOOR UNIT DX HEATING COIL:Heating Coil Heating Rate',
    'VRF Heat Pump Cooling Electricity Rate',
    'VRF Heat Pump Heating Electricity Rate',
    'VRF Heat Pump Cooling Electricity Energy',
    'VRF Heat Pump Heating Electricity Energy',
    'Heating Coil Heating Rate',
    'Cooling Coil Total Cooling Rate',
    'Zone Air Volume',
    'Zone Floor Area',
    'Zone Thermal Comfort Fanger Model PMV',
    'Zone Thermal Comfort Fanger Model PPD',
]
#: The totals of each zone: the part of the names of the units whose energy is added up (see :func:`_parts_of_total`),
#: and the name of the total.
ZONE_TOTALS = {
    'VRF INDOOR UNIT': 'Total Energy Demand (Wh)',
    'VRF OUTDOOR UNIT': 'Total Energy Consumption (Wh)',
}
# The outputs that each total adds up, in capitals and up to the word of their rate (W) or of their energy (J): the
# loads of the coils, and the electricity of the outdoor units ('Electric' before EnergyPlus 9.4)
_TOTAL_PARTS = {
    'Total Energy Demand (Wh)': r':(?:COOLING COIL TOTAL COOLING|HEATING COIL HEATING)',
    'Total Energy Consumption (Wh)': r':VRF HEAT PUMP (?:COOLING|HEATING|DEFROST|CRANKCASE HEATER|BASIN HEATER|'
                                     r'EVAPORATIVE CONDENSER PUMP) ELECTRIC(?:ITY)?',
}
#: The outputs with block and building values: the part of the names of their columns, and the name of the value (the
#: totals of energy only add up some of those columns: see :func:`_parts_of_total`).
LEVEL_OUTPUTS = {
    'Zone Operative Temperature': 'Zone Operative Temperature (°C)',
    'Comfortable Hours_No Applicability': 'Comfortable Hours_No Applicability (h)',
    'Comfortable Hours_Applicability': 'Comfortable Hours_Applicability (h)',
    'Discomfortable Applicable Hot Hours': 'Discomfortable Applicable Hot Hours (h)',
    'Discomfortable Applicable Cold Hours': 'Discomfortable Applicable Cold Hours (h)',
    'Discomfortable Non Applicable Hot Hours': 'Discomfortable Non Applicable Hot Hours (h)',
    'Discomfortable Non Applicable Cold Hours': 'Discomfortable Non Applicable Cold Hours (h)',
    'Ventilation Hours': 'Ventilation Hours (h)',
    'AFN Zone Infiltration Volume': 'AFN Zone Infiltration Volume (m3)',
    'AFN Zone Infiltration Air Change Rate': 'AFN Zone Infiltration Air Change Rate (ach)',
    'AFN Zone Ventilation Volume': 'AFN Zone Ventilation Volume (m3)',
    'AFN Zone Ventilation Air Change Rate': 'AFN Zone Ventilation Air Change Rate (ach)',
    'Cooling Coil Total Cooling Rate': 'Cooling Coil Total Cooling Rate (Wh)',
    'Heating Coil Heating Rate': 'Heating Coil Heating Rate (Wh)',
    'VRF Heat Pump Cooling Electricity Energy': 'VRF Heat Pump Cooling Electricity Energy (Wh)',
    'VRF Heat Pump Heating Electricity Energy': 'VRF Heat Pump Heating Electricity Energy (Wh)',
    'Coil': 'Total Energy Demand (Wh)',
    'VRF OUTDOOR UNIT': 'Total Energy Consumption (Wh)',
    'Zone Thermal Comfort Fanger Model PMV': 'PMV',
    'Zone Thermal Comfort Fanger Model PPD': 'PPD (%)',
    # Reported by the setpoints based on the PMV
    pmv_index_columns.MEAN_AIR_TEMPERATURE: f'{pmv_index_columns.MEAN_AIR_TEMPERATURE} (°C)',
    # The SET of Pierce and the cooling effect of ASHRAE 55 ('SET_Pierce (°C)'...; _of_output does not take the
    # longer ones, such as 'Zone Thermal Comfort Pierce Model Standard Effective Temperature PMV', for 'Zone Thermal
    # Comfort Pierce Model Standard Effective Temperature')
    **indoor_adaptation.ENERGYPLUS_OUTPUTS,
}
#: The floor area and the air volume of the zones, whose block and building sums the energy is divided by.
GEOMETRY_OUTPUTS = {
    'Zone Air Volume': 'Zone Air Volume (m3)',
    'Zone Floor Area': 'Zone Floor Area (m2)',
}
# The parts of the names of the outputs of the HVAC systems of the zones, in capitals, whose energy is that of all the
# zones that a zone with a multiplier stands for (see _of_one_zone): the outputs of the example files of EnergyPlus 25.1
# that are 3 times higher with a multiplier of 3
_HVAC_SYSTEM_OUTPUTS = ('COIL', 'VRF INDOOR UNIT', 'VRF OUTDOOR UNIT', 'IDEAL LOADS', ':FAN ', ':BASEBOARD ',
                        ':ZONE AIR TERMINAL ', ':ZONE MECHANICAL VENTILATION ', ':ZONE PACKAGED TERMINAL ',
                        ':ZONE SYSTEM PREDICTED ', ':ZONE UNIT HEATER ', ':ZONE UNIT VENTILATOR ',
                        ':ZONE VRF AIR TERMINAL ', ':ZONE WATER TO AIR HEAT PUMP ', ':ZONE WINDOW AIR CONDITIONER ',
                        ':VRF HEAT PUMP ')
_WHOLE_BUILDING = 'WHOLE BUILDING:FACILITY TOTAL HVAC ELECTRICITY DEMAND RATE'
_FREQUENCY_TOKENS = {'timestep': 'Timestep', 'hourly': 'Hourly', 'daily': 'Daily', 'monthly': 'Monthly',
                     'runperiod': 'RunPeriod'}


def standard_outputs() -> list:
    """The parts of the names of the columns that Table keeps with ``standard_outputs=True``."""
    return (STANDARD_OUTPUTS + list(pmv_index_columns.standard_outputs())
            + list(optional_output_columns.standard_outputs()) + list(indoor_adaptation.ENERGYPLUS_OUTPUTS))


def wanted_outputs(columns, source_frequency: str, standard: bool = False, output_cols_to_keep=None) -> list:
    """The outputs asked for among the names of the outputs of a CSV file: the standard ones of accim
    (:func:`standard_outputs`, whatever the case: EnergyPlus writes the names of the schedules in capitals), and then
    those of ``output_cols_to_keep``, by their exact names."""
    token = f'({_FREQUENCY_TOKENS[source_frequency]})'.upper()
    if standard:
        names = [name.upper() for name in standard_outputs()]
        columns = [column for column in columns
                   if token in column.upper() and any(name in column.upper() for name in names)]
    if output_cols_to_keep is not None:
        wanted = set(output_cols_to_keep)
        columns = [column for column in columns if column in wanted and token in column.upper()]
    return list(columns)


def keep_outputs(rows, source_frequency: str, standard: bool = False, output_cols_to_keep=None):
    """Leave in the rows of a simulation (:class:`simulation_csv.SimulationRows`) the outputs asked for
    (:func:`wanted_outputs`); the columns of the dates and of the hours of the rows stay.

    :return: The table with the columns kept.
    """
    fixed = ['Date/Time', simulation_csv.HOURS] + simulation_csv.DATE_PARTS[source_frequency]
    outputs = [column for column in rows.columns if column not in fixed]
    kept = set(fixed) | set(wanted_outputs(outputs, source_frequency, standard, output_cols_to_keep))
    return rows[[column for column in rows.columns if column in kept]]


def zones_of_ems_suffixes(building) -> Dict[str, str]:
    """The occupied zones of a model and the suffixes of their EMS objects, ``{suffix: name of the zone}``
    ('Block1_Zone1': 'Block1:Zone1').

    :param building: The model, read with eppy (:func:`accim.sim.accis.load_idf`).
    """
    import warnings
    from accim.sim.targets import resolve_targets

    with warnings.catch_warnings():
        # The warning about remainder spaces is for addAccis
        warnings.simplefilter('ignore')
        return {target.ems_suffix: target.zone_name for target in resolve_targets(building)}


def floor_areas_of_ems_suffixes(building) -> Dict[str, float]:
    """The floor areas (m2) of the occupied zones of a model, by the suffixes of their EMS objects in capitals: those of
    their Zone objects or, without them, the sums of their floors; 0 if the model has neither.

    :param building: The model, read with eppy (:func:`accim.sim.accis.load_idf`).
    """
    from accim.sim.hvac.comfort_averages import _floor_areas

    areas, _ = _floor_areas(building)
    return {suffix.upper(): areas.get(zone.strip().upper(), 0.0)
            for suffix, zone in zones_of_ems_suffixes(building).items()}


def constant_columns(columns) -> list:
    """The columns of the floor area and the air volume of the zones, which have one value in a simulation."""
    return [column for column in columns if any(output in column for output in GEOMETRY_OUTPUTS)]


def rate_columns(columns) -> list:
    """The columns in W that are rates of energy (not the outputs in W that are not, such as the corrected activity
    level of the ePMV, in W/person): Table turns them into the energy of each row."""
    power = [name.upper() for name in pmv_index_columns.power_outputs()]
    return [column for column in columns
            if simulation_csv.column_units(column) == 'W' and not any(name in column.upper() for name in power)]


def rows_not_fully_aggregated(df, frequency: str, source_frequency: str, rows_per_hour: int = 1):
    """The rows of the table that do not aggregate the rows of a whole hour, day, month or year of the files
    (their column 'count'), or None if the table has the rows of the files as they are.

    Run periods that do not cover whole periods have such rows: their sums are those of the part simulated.
    """
    count = df['count']
    hourly_source = source_frequency in ('hourly', 'timestep')
    if frequency == 'hourly':
        return df[count != rows_per_hour]
    if frequency == 'daily':
        return df[count != (24 * rows_per_hour if hourly_source else 1)]
    if frequency == 'monthly' and source_frequency != 'monthly':
        unit = 24 * rows_per_hour if hourly_source else 1
        return df[~count.isin([days * unit for days in (28, 29, 30, 31)])]
    if frequency == 'runperiod':
        unit = 24 * rows_per_hour if hourly_source else 1
        whole = {'monthly': [12], 'runperiod': [1]}.get(source_frequency, [365 * unit, 366 * unit])
        return df[~count.isin(whole)]
    return None


@dataclass
class TableZones:
    """The zones of the model of a table, with the names that Table gives them in its columns.

    :ivar occupied: The occupied zones ('BLOCK1:ZONE1'; a zone named after its space, or given a block with
        ``block_zone_hierarchy``, has that name).
    :ivar hvac: The zones with a thermostat, as the model names them.
    :ivar blocks: The blocks of the occupied zones.
    :ivar names_in_columns: ``{zone of the model in capitals: its name in the columns}``.
    :ivar column_names: The names of all the zones in the columns: the occupied ones and the others of the model.
    :ivar excluded: The zones left out of the block and building values, in capitals.
    :ivar multipliers: ``{zone: times}``, for the zones that the model counts several times
        (:func:`zone_multipliers`), by their names in the columns, in capitals.
    """
    occupied: List[str]
    hvac: List[str]
    blocks: List[str]
    names_in_columns: Dict[str, str]
    column_names: List[str]
    excluded: List[str] = field(default_factory=list)
    multipliers: Dict[str, float] = field(default_factory=dict)
    _zones_of_columns: Dict[str, Optional[str]] = field(default_factory=dict, repr=False)

    def zone_of(self, column: str) -> Optional[str]:
        """The zone of a column: the longest of the names of the zones that it contains (so that the columns of
        Block1:Zone10 are not taken for those of Block1:Zone1), or None."""
        if column not in self._zones_of_columns:
            self._zones_of_columns[column] = _longest_name_in(column, self.column_names)
        return self._zones_of_columns[column]

    def in_block(self, column: str, block: str) -> bool:
        """Whether a column is of a block: that of its zone, or, for the columns of no zone, the longest of the
        names of the blocks that it contains as whole names (not 'B1' in ``AB1_...``)."""
        zone = self.zone_of(column)
        if zone is None:
            text = simulation_csv.split_units(column)[0].upper()
            whole = [name for name in self.blocks
                     if re.search(rf'(?<![A-Z0-9]){re.escape(name.upper())}(?![A-Z0-9])', text)]
            return bool(whole) and max(whole, key=len).upper() == block.upper()
        return ':' in zone and zone.split(':')[0].upper() == block.upper()

    def multiplier(self, column: str) -> float:
        """The times that the model counts the zone of a column (1 for the columns of no zone)."""
        zone = self.zone_of(column)
        return 1 if zone is None else self.multipliers.get(zone.upper(), 1)

    def is_excluded(self, column: str) -> bool:
        """Whether a column is of a zone left out of the block and building values."""
        zone = self.zone_of(column)
        return zone is not None and zone.upper() in self.excluded

    def in_levels(self, column: str) -> bool:
        """Whether a column that is not of energy counts in the block and building values: those of the occupied
        zones but the excluded ones, and those of no zone."""
        zone = self.zone_of(column)
        return zone is None or (zone in self.occupied and not self.is_excluded(column))

    def exclude(self, zones) -> None:
        """Leave zones out of the block and building values.

        :raises ValueError: If one of them is not an occupied zone.
        """
        zones = [str(zone).strip() for zone in zones or [] if str(zone).strip()]
        occupied = {zone.upper() for zone in self.occupied}
        unknown = [zone for zone in zones if zone.upper() not in occupied]
        if unknown:
            raise ValueError(f'level_excluded_zones has zones that are not occupied zones of the model: {unknown}. '
                             f'The occupied zones are: {self.occupied}.')
        self.excluded = [zone.upper() for zone in zones]


def zone_multipliers(building) -> Dict[str, float]:
    """The times that EnergyPlus counts each zone of a model, for the zones that it does not count once: the
    ``Multiplier`` of the zone times the ``Zone List Multiplier`` of the ``ZoneGroup`` of its zone list.

    :param building: The model, read with eppy.
    :return: ``{name of the zone in capitals: times}``.
    """
    from accim.utils.people import _get_field, _get_objects_if_in_idd

    def number(obj, name) -> float:
        # A blank field, or one that the object does not have, is 1
        try:
            return float(_get_field(obj, name) or 1)
        except ValueError:
            return 1.0

    times = {_get_field(zone, 'Name').upper(): number(zone, 'Multiplier')
             for zone in _get_objects_if_in_idd(building, 'Zone')}
    lists = {_get_field(zone_list, 'Name').upper(): zone_list
             for zone_list in _get_objects_if_in_idd(building, 'ZoneList')}
    for group in _get_objects_if_in_idd(building, 'ZoneGroup'):
        zone_list = lists.get(_get_field(group, 'Zone_List_Name').upper())
        for zone in zone_list.fieldvalues[2:] if zone_list is not None else ():
            zone = str(zone).strip().upper()
            if zone in times:
                times[zone] *= number(group, 'Zone_List_Multiplier')
    return {zone: value for zone, value in times.items() if value != 1}


def find_zones(df, building, block_zone_hierarchy: Optional[dict] = None):
    """Name the columns of the table after the zones of the model, and find its occupied zones and blocks.

    The names of the columns are put in capitals. The outputs of the occupants and of the EMS of each occupied zone
    get the name of the zone (:func:`_occupied_zones`); a zone named after its space gets that name; and the zones
    whose names do not have the pattern 'block:zone' of DesignBuilder get the block that ``block_zone_hierarchy``
    gives them.

    :param df: The table, with the columns of the CSV files.
    :param building: The model, read with eppy.
    :param block_zone_hierarchy: ``{block: [zones]}`` for the occupied zones without the pattern 'block:zone'. It may
        have the other zones (and spaces) of the model too, such as the corridors: they are left out.
    :return: The table and its :class:`TableZones`.
    :raises ValueError: If the model has occupied zones without that pattern and ``block_zone_hierarchy`` does not
        give each of them one block, or if it has names that are not zones of the model.
    """
    df.columns = [str(column).upper() for column in df.columns]
    all_zones = [zone.Name for zone in building.idfobjects['ZONE']]
    try:
        spacelists = len(building.idfobjects['SPACELIST']) > 0
    except KeyError:
        # The IDDs before EnergyPlus 9.6 have no SpaceLists
        spacelists = False

    # The occupied zones, from the targets of the EMS of accim (one for each occupied zone), and the columns of the
    # outputs of the occupants whose names do not identify their zone, renamed after it
    zone_names, renamed = _occupied_zones(building, list(df.columns), spacelists)
    df = _rename_and_merge_columns(df, renamed)
    if spacelists:
        # A zone of one occupant instance placed through a SpaceList named like the Space Type of its space
        # (OpenStudio) is named after its space; the other zones keep their names. In one pass, so that the name of
        # a zone is not replaced within the name of another
        occupied = list(zone_names.values())
        df.columns = _replace_names(
            df.columns, {zone: name.upper() for zone, name in zone_names.items() if name.upper() != zone},
            [zone.upper() for zone in all_zones])
    else:
        # The zones whose names the columns contain (the longest, so that Block1:Zone1 is not found in the columns
        # of Block1:Zone10)
        column_zones = {_longest_name_in(column, all_zones) for column in df.columns}
        occupied = [zone for zone in all_zones if zone in column_zones]
    occupied = list(dict.fromkeys(occupied))

    hierarchy: Dict[str, List[str]] = {}
    without_block = [zone for zone in occupied if len(zone.split(':')) != 2]
    if without_block:
        # The zones whose names already have the pattern block:zone keep them (a zone of several spaces in a model
        # with SpaceLists, for instance), so only the others need a block
        with_block = [zone.upper() for zone in occupied if len(zone.split(':')) == 2]
        if block_zone_hierarchy is None:
            raise ValueError(
                f"The names of the occupied zones {without_block} do not have the pattern 'block:zone', so Table "
                f"needs the block of each one: block_zone_hierarchy={{'Block1': {without_block}}}, for instance, "
                f"puts them in one block (a dictionary {{block: [zones]}}).")
        known = {zone.upper() for zone in without_block}
        from accim.utils.people import get_energyplus_spaces

        in_model = {str(zone).strip().upper() for zone in all_zones} | set(with_block) | known
        for zone in get_energyplus_spaces(building).values():
            in_model.update(str(space).strip().upper() for space in zone['spaces'])
        unknown = [str(zone) for zones in block_zone_hierarchy.values() for zone in zones
                   if str(zone).strip().upper() not in in_model]
        # The zones that are not occupied have no outputs to name
        hierarchy = {str(block).upper(): [str(zone).strip().upper() for zone in zones
                                          if str(zone).strip().upper() in known]
                     for block, zones in block_zone_hierarchy.items()}
        given = [zone for zones in hierarchy.values() for zone in zones]
        repeated = sorted({zone for zone in given if given.count(zone) > 1})
        missing = [zone for zone in without_block if zone.upper() not in given]
        if unknown or repeated or missing:
            problems = ([f'names that are not zones of the model: {unknown}'] if unknown else []) \
                + ([f'zones in more than one block: {repeated}'] if repeated else []) \
                + ([f'no block for the zones: {missing}'] if missing else [])
            raise ValueError(f"block_zone_hierarchy has {'; '.join(problems)}. The occupied zones that need a "
                             f"block, each in one, are: {without_block}.")
        # In one pass, so that the name of a zone is not replaced within the name of another, nor twice
        df.columns = _replace_names(
            df.columns, {zone: block + '_' + zone for block in hierarchy for zone in hierarchy[block]},
            with_block + [name.upper() for name in zone_names.values()] + [zone.upper() for zone in all_zones])
        occupied = list(with_block) + [f'{block}:{zone}' for block in hierarchy for zone in hierarchy[block]]
    occupied = list(dict.fromkeys(occupied))

    # The name of each occupied zone in the columns, once named after its space and given its block, to find the
    # outputs of its HVAC system and its floor area
    names_in_columns = {}
    for zone, name in zone_names.items():
        block = next((block for block in hierarchy if name.upper() in hierarchy[block]), None)
        names_in_columns[zone] = name if block is None else f'{block}:{name.upper()}'
    in_hierarchy = {zone: f'{block}:{zone}' for block in hierarchy for zone in hierarchy[block]}
    multipliers = {str(names_in_columns.get(zone, in_hierarchy.get(zone, zone))).upper(): times
                   for zone, times in zone_multipliers(building).items()}
    column_names = list(occupied)
    in_capitals = {name.upper() for name in column_names}
    for zone in all_zones:
        name = names_in_columns.get(zone.upper(), zone)
        if name.upper() not in in_capitals:
            column_names.append(name)
            in_capitals.add(name.upper())

    hvac = list(dict.fromkeys(thermostat.Zone_or_ZoneList_Name
                              for thermostat in building.idfobjects['ZoneControl:Thermostat']
                              if not is_idle_thermostat(thermostat)))
    blocks = list(dict.fromkeys(zone.split(':')[0] for zone in occupied))

    # The columns that still have the name of a zone with '_' ('BLOCK1_ZONE1') get it with ':', as they are, in capitals
    df.columns = _replace_names(
        df.columns, {zone.replace(':', '_'): zone for zone in occupied if zone == zone.upper()}, occupied)
    return df, TableZones(occupied, hvac, blocks, names_in_columns, column_names, multipliers=multipliers)


def _sum_of(df, columns: list, multiplier=lambda column: 1):
    """The sum of some columns in each row, each one as many times as its zone counts (``multiplier(column)``): that
    of the values that the row has, and no value (NaN), not 0, in the rows without any, such as those of the
    simulations that do not report the output."""
    times = [multiplier(column) for column in columns]
    values = df[columns] if all(n == 1 for n in times) else df[columns] * times
    return values.sum(axis=1, min_count=1)


def _mean_of(df, columns: list, multiplier=lambda column: 1):
    """The mean of some columns in each row, each one as many times as its zone counts, of the values that the row
    has."""
    times = [multiplier(column) for column in columns]
    if all(n == 1 for n in times):
        return df[columns].mean(axis=1)
    return _sum_of(df, columns, multiplier) / (df[columns].notna() * times).sum(axis=1)


def _mean_energy_of(df, columns: list, zones: TableZones):
    """The mean over the zones of the energy of each one, which is the sum of its columns (those of its cooling and of
    its heating, or of its several coils). Each unit of no zone, such as an outdoor unit of several zones, counts as a
    zone: as many as have the same output, since the cooling coil and the heating coil of an air loop, which are one
    unit, have different names."""
    of_zones, of_units = {}, {}
    for column in columns:
        zone = zones.zone_of(column)
        if zone is None:
            of_units.setdefault(column.rpartition(':')[2], []).append(column)
        else:
            of_zones.setdefault(zone, []).append(column)
    # How many of them have a value in each row: the simulations of a table can be of several models
    count = sum(df[found].notna().any(axis=1) * zones.multiplier(found[0]) for found in of_zones.values())
    if of_units:
        count = count + pd.concat([df[found].notna().sum(axis=1) for found in of_units.values()], axis=1).max(axis=1)
    return _sum_of(df, columns, zones.multiplier) / count


def _parts_of_total(columns, total: str) -> list:
    """The columns that a total of energy adds up (:data:`_TOTAL_PARTS`): the loads of the coils, or the electricity of
    the outdoor units. The other outputs of those units are not part of it: the sensible and latent loads, which are
    parts of the total one, the rates that the EMS reads, the COP... If the file has both the rate (W) and the energy
    (J) of an output, only one of them is."""
    parts = {}
    for column in columns:
        found = re.search(f'{_TOTAL_PARTS[total]}(?= (?:RATE|POWER|ENERGY) )', column)
        if found:
            parts.setdefault(column[:found.end()], column)
    return list(parts.values())


def _in_watt_hours(df, columns: list):
    """The table with the energy of some columns in Wh, if it is in J; their names do not change."""
    in_joules = {column: df[column] / 3600 for column in columns if simulation_csv.column_units(column) == 'J'}
    return df.assign(**in_joules) if in_joules else df


def _of_one_zone(df, zones: TableZones):
    """Give the energy of the HVAC systems of the zones that the model counts several times as that of one zone.

    EnergyPlus gives the systems of a zone the loads of all the zones that it stands for, so the energy of its coils,
    VRF units and other equipment is that of all of them (as in the meters), whereas the other outputs of the zone
    (temperatures, hours, air volumes, floor area...) are those of one zone.
    """
    of_all = {column: df[column] / zones.multiplier(column) for column in df.columns
              if simulation_csv.column_units(column) in ('W', 'J')
              and any(name in column for name in _HVAC_SYSTEM_OUTPUTS) and zones.multiplier(column) != 1}
    return df.assign(**of_all) if of_all else df


def add_energy_totals(df, zones: TableZones):
    """Turn the energy of the VRF outdoor units of accim, and that of those of the zones whose names are others, from J
    into Wh (that of the units of several zones stays in J), and add the totals of each zone with a thermostat:
    its demand (the coils of its indoor unit) and its consumption (the electricity of its outdoor unit;
    :func:`_parts_of_total`). The total of a zone has no value in the simulations that do not report any of its
    outputs. The energy of a zone that the model counts several times is given as that of one zone
    (:func:`_of_one_zone`).

    The columns in J of the outdoor units are named '[W]' from here on, as the rates that the reader turned into
    the energy of each row, until :func:`label_energy` names them all.

    :return: The table and ``{column of a zone total: name of the zone in the columns}``.
    """
    df = _of_one_zone(df, zones)
    in_watt_hours = {}
    for column in df.columns:
        name, units = simulation_csv.split_units(column)
        if '[J]' in units and ('VRF OUTDOOR UNIT' in name
                               or (':VRF HEAT PUMP ' in name and zones.zone_of(column) is not None)):
            df[column] = df[column] / 3600
            in_watt_hours[column] = name + units.replace('[J]', '[W]')
    df = df.rename(columns=in_watt_hours)

    totals, zone_total_columns = {}, {}
    for output, name in ZONE_TOTALS.items():
        parts = _parts_of_total([column for column in df.columns if output in column], name)
        if not parts:
            continue
        energy = _in_watt_hours(df, parts)
        for zone in zones.hvac:
            # The columns of the zone have the name that it has in Table
            zone_name = zones.names_in_columns.get(zone.upper(), zone)
            column = f'{zone}_{name} (summed)_pymod'
            totals[column] = _sum_of(energy, [part for part in parts
                                              if (zones.zone_of(part) or '').upper() == zone_name.upper()])
            zone_total_columns[column] = zone_name
    if totals:
        df = pd.concat([df, pd.DataFrame(totals, index=df.index)], axis=1)
    return df, zone_total_columns


def add_level_values(df, zones: TableZones, level, level_agg_func, normalised_energy_units: bool):
    """Add the block and building values of the outputs of the zones: their sums and their means over the occupied
    zones of each block and of the building, but the excluded ones (``<block>_Total_<output> (summed)``,
    ``Building_Total_<output> (mean)``...), and, to divide the energy by them, the sums of the floor areas and of
    the air volumes. They have no value in the simulations that do not report the output in any of those zones. The
    energy of a zone is the sum of its columns, also in the means (:func:`_mean_energy_of`), and that of the zones
    without occupants counts too: the building has the energy of all its systems.

    Each zone counts as many times as the model says (:func:`zone_multipliers`): a zone x that stands for m zones adds
    m · x to the sums, and has the weight m in the means.
    """
    blocks = zones.blocks if any('block' in item for item in level) else []
    building = any('building' in item for item in level)
    sums = any('sum' in item for item in level_agg_func)
    means = any('mean' in item for item in level_agg_func)
    source_columns = [column for column in df.columns if '_pymod' not in column.lower()]
    counted = [column for column in source_columns if zones.in_levels(column)]
    counted_energy = [column for column in source_columns if not zones.is_excluded(column)]

    def of_output(output, columns):
        found = [column for column in columns if _of_output(column, output)]
        total = LEVEL_OUTPUTS.get(output)
        return _parts_of_total(found, total) if total in _TOTAL_PARTS else found

    def columns_of(output, block=None):
        columns = counted_energy if '(Wh)' in LEVEL_OUTPUTS.get(output, '') else counted
        return of_output(output, [column for column in columns if block is None or zones.in_block(column, block)])

    new = {}
    if normalised_energy_units:
        for output, name in GEOMETRY_OUTPUTS.items():
            for block in blocks:
                new[f'{block}_Total_{name} (summed)_pymod'] = _sum_of(df, columns_of(output, block), zones.multiplier)
            if building:
                new[f'Building_Total_{name} (summed)_pymod'] = _sum_of(df, columns_of(output), zones.multiplier)
    present = {output: found for output in LEVEL_OUTPUTS if (found := of_output(output, source_columns))}
    # The energy of the outdoor units of several zones, which are not those of accim, is in J
    values = _in_watt_hours(df, [column for output, found in present.items() if '(Wh)' in LEVEL_OUTPUTS[output]
                                 for column in found])
    for group, block in [(block, block) for block in blocks] + ([('Building', None)] if building else []):
        for output in present:
            columns, name = columns_of(output, block), LEVEL_OUTPUTS[output]
            if sums:
                new[f'{group}_Total_{name} (summed)_pymod'] = _sum_of(values, columns, zones.multiplier)
            if means:
                new[f'{group}_Total_{name} (mean)_pymod'] = (
                    _mean_energy_of(values, columns, zones) if '(Wh)' in name
                    else _mean_of(values, columns, zones.multiplier))
    if new:
        df = pd.concat([df, pd.DataFrame(new, index=df.index)], axis=1)

    # The block and building values of the outputs of the zones of the setpoints based on the PMV and of the optional
    # outputs of the ACCIS, named as with rename_cols
    zone_outputs = pmv_index_columns.zone_columns(df.columns, zones.zone_of, zones.occupied)
    zone_outputs.update(optional_output_columns.zone_columns(df.columns, zones.zone_of, zones.occupied))
    return _add_zone_output_levels(df, zone_outputs, level, level_agg_func, zones.blocks, zones.in_block,
                                   zones.is_excluded, zones.multiplier)


def _group_of(column: str, blocks: List[str]) -> Optional[str]:
    """The block, or 'Building', of a column of block or building values ('Block1_Total_...'), by its whole name (not
    'B1' for 'AB1_Total_...'); None for the other columns."""
    found = [group for group in [*blocks, 'Building'] if column.startswith(f'{group}_Total_')]
    return max(found, key=len) if found else None


def energy_units(normalised_energy_units: bool, energy_units_in_kwh: bool) -> str:
    """The units of the energy of a table: '(kWh/m2)', '(Wh/m2)', '(kWh)' or '(Wh)'."""
    return f"({'k' if energy_units_in_kwh else ''}Wh{'/m2' if normalised_energy_units else ''})"


def _units_of_energy(column: str, units: str):
    """Where the name of a column of Table has some units of energy ('(Wh)'), ignoring the case, as a match of ``re``,
    or None: at its end, or before its frequency or how it was added up ('(HOURLY)', ' (summed)'), since a zone may have
    the same text in its name."""
    return re.search(rf'{re.escape(units)}(?=(?: ?\([^()]*\))?(?:_pymod)?$)', column, re.IGNORECASE)


def label_energy(df, zones: TableZones, zone_total_columns: dict, normalised_energy_units: bool,
                 energy_units_in_kwh: bool, verbose: bool = True):
    """Name the columns of energy with their units, after dividing them by the floor area (with
    ``normalised_energy_units``) and by 1000 (with ``energy_units_in_kwh``).

    The energy of each zone is divided by the floor area of the zone, and the block and building totals, and the
    electricity of the whole building, by the floor area of the occupied zones of the block or of the building but
    the excluded ones. The columns whose zone or floor area is not found are not divided: their units are not per m2
    ('(kWh)'), and they are listed.

    :return: The table, with its columns without the mark of the columns that Table adds.
    """
    power = [name.upper() for name in pmv_index_columns.power_outputs()]
    df = df.rename(columns={name + units: name + units.replace('[W]', '(Wh)')
                            for name, units in map(simulation_csv.split_units, df.columns)
                            if '[W]' in units and not any(output in name.upper() for output in power)})
    units = energy_units(normalised_energy_units, energy_units_in_kwh)
    not_normalised = []

    if normalised_energy_units:
        # The floor area of each zone is the EMS output named after it
        zone_floor_areas = {}
        for column in df.columns:
            if 'ZONE FLOOR AREA' in column.upper() and '_pymod' not in column.lower() \
                    and zones.zone_of(column) is not None:
                zone_floor_areas.setdefault(zones.zone_of(column).upper(), column)
        without_floor_area = []

        def per_area(column, area):
            area = area.where(area > 0)
            if area.isna().any():
                without_floor_area.append(column)
            return df[column] / area

        def total_area(group):
            return df.get(f"{group}_Total_{GEOMETRY_OUTPUTS['Zone Floor Area']} (summed)_pymod")

        building_area = total_area('Building')
        if building_area is None:
            # Without the building values (level), the floor area of the occupied zones but the excluded ones
            areas = [column for column in zone_floor_areas.values() if not zones.is_excluded(column)]
            building_area = _sum_of(df, areas, zones.multiplier)
        for column in list(df.columns):
            if not _units_of_energy(column, '(Wh)'):
                continue
            if _WHOLE_BUILDING in column.upper():
                df[column] = per_area(column, building_area)
                continue
            if column in zone_total_columns or not column.endswith('_pymod'):
                zone = zone_total_columns.get(column, zones.zone_of(column))
                if zone is not None and zone.upper() in zone_floor_areas:
                    df[column] = df[column] / df[zone_floor_areas[zone.upper()]]
                else:
                    not_normalised.append(column)
                continue
            group = _group_of(column, zones.blocks)
            if group is not None:
                df[column] = per_area(column, building_area if group == 'Building' else total_area(group))
        if not_normalised and verbose:
            print('The following energy columns have not been divided by a floor area, because their zone or its '
                  f'floor area has not been found, so their units are {energy_units(False, energy_units_in_kwh)}:')
            print(*not_normalised, sep='\n')
        if without_floor_area and verbose:
            print('The following block and building totals of energy have no value (NaN) in the simulations '
                  'without the floor areas of the zones: their CSV files do not have the EMS outputs Zone Floor '
                  'Area of AddAccis (as those of the setpoints based on the PMV), and their eio files are not beside '
                  'them. Put them there, or make the table with normalised_energy_units=False to have their energy:')
            print(*dict.fromkeys(without_floor_area), sep='\n')

    as_they_are = dict.fromkeys(not_normalised, energy_units(False, energy_units_in_kwh))
    renamed = {}
    for column in df.columns:
        found = _units_of_energy(column, '(Wh)')
        if found:
            if energy_units_in_kwh:
                df[column] = df[column] / 1000
            renamed[column] = column[:found.start()] + as_they_are.get(column, units) + column[found.end():]
    df = df.rename(columns=renamed)
    return df.set_axis([column[:-6] if column.endswith('_pymod') else column for column in df.columns], axis=1)


def add_name_columns(df, split_epw_names: bool):
    """Add the columns of the fields of the names of the simulations (:data:`NAME_COLUMNS`, in capitals) and, with
    ``split_epw_names``, those of the parts of the names of their EPW files (:data:`EPW_COLUMNS`)."""
    names = [column.upper() for column in NAME_COLUMNS]
    fields = {source: simulation_csv.name_fields(source) for source in df['SOURCE'].unique()}
    # All the new columns at once: adding them one by one to a table of hundreds of columns makes pandas warn of its
    # fragmentation in each one
    new = pd.DataFrame([fields[source] for source in df['SOURCE']], index=df.index, columns=names)
    new['EPW'] = new['EPW'].str[:-4]
    if split_epw_names:
        parts = {epw: simulation_csv.split_epw_name(epw) for epw in new['EPW'].unique()}
        for column in EPW_COLUMNS:
            new[column] = [parts[epw][column] for epw in new['EPW']]
    if any(column in df.columns for column in new.columns):
        # A table that has some of them already keeps them where they are
        df[list(new.columns)] = new
    else:
        df = pd.concat([df, new], axis=1)
    df['SOURCE'] = df['SOURCE'].str[:-4]
    return df


def tidy_dates(df, frequency: str):
    """Leave the parts of the dates of the table as texts of two digits, and the hours as the hour in which each
    row begins ('00' to '23'): EnergyPlus labels the hours and the timesteps with their end."""
    parts = {'monthly': ['MONTH'], 'daily': ['DAY', 'MONTH'], 'hourly': ['DAY', 'MONTH', 'HOUR'],
             'timestep': ['DAY', 'MONTH', 'HOUR', 'MINUTE']}.get(frequency, [])
    for part in parts:
        values = df[part]
        missing = values.isna() | (values.astype(str).str.len() == 0)
        if missing.any():
            # A date that could not be read gets the part between those of its neighbours
            numbers = pd.to_numeric(values.where(~missing), errors='coerce')
            between = ((numbers.shift(1) + numbers.shift(-1)) / 2).round()
            values = values.where(~missing, between.astype('Int64').astype(str))
        df[part] = values.astype(str).str.pad(width=2, side='left', fillchar='0')
    if frequency == 'hourly':
        df['HOUR'] = (pd.to_numeric(df['HOUR']) - 1).astype(str).str.pad(width=2, side='left', fillchar='0')
    elif frequency == 'timestep':
        # The timesteps that end an hour (minute 00, such as 01:00) are the last ones of the hour before
        ends_an_hour = pd.to_numeric(df['MINUTE'], errors='coerce').fillna(0) == 0
        df['HOUR'] = (pd.to_numeric(df['HOUR']) - ends_an_hour.astype(int)).astype(str).str.pad(
            width=2, side='left', fillchar='0')
    return df


def order_and_name_columns(df, source_frequency: str, split_epw_names: bool):
    """Put the columns of the simulations and of the dates first, and give them their names ('Source', 'Model'...
    'EPW', 'Count', 'Date/time', 'Month'...).

    :return: The table and the names of the columns of the dates.
    """
    names = [column.upper() for column in NAME_COLUMNS]
    dates = [column.upper() for column in ['Date/Time'] + simulation_csv.DATE_PARTS[source_frequency]]
    first = ['SOURCE'] + names + ['COUNT'] + (EPW_COLUMNS if split_epw_names else []) + dates
    df = df[first + [column for column in df.columns if column not in first]]
    renamed = {'SOURCE': 'Source', 'COUNT': 'Count'}
    renamed.update({column.upper(): column for column in NAME_COLUMNS})
    renamed.update({column: column.capitalize() for column in dates})
    return df.rename(columns=renamed).reset_index(drop=True)


def rename_outputs(df, zones: TableZones, source_frequency: str, units: str):
    """Give the outputs of EnergyPlus and of the ACCIS the names of Table: '<zone>_<output> (units)' for those of
    the occupied zones ('BLOCK1:ZONE1_Cooling Energy Demand (kWh/m2)'), and the name of the output for the others
    ('Site Outdoor Air Drybulb Temperature (°C)'). The energy of the coils of a zone that get the same name is added up.

    :param units: The units of the energy of the table (:func:`energy_units`); the columns that are not divided by a
        floor area have them without '/m2' (:func:`label_energy`).
    """
    token = _FREQUENCY_TOKENS[source_frequency]

    def units_of(column):
        found = [text for text in (units, units.replace('/m2', '')) if _units_of_energy(column, text)]
        return f' {found[0]}' if found else ''

    of_zones = {
        'EMS:Comfortable Hours_No Applicability': 'Comfortable Hours_No Applicability (h)',
        'EMS:Comfortable Hours_Applicability': 'Comfortable Hours_Applicability (h)',
        'EMS:Discomfortable Applicable Hot Hours': 'Discomfortable Applicable Hot Hours (h)',
        'EMS:Discomfortable Applicable Cold Hours': 'Discomfortable Applicable Cold Hours (h)',
        'EMS:Discomfortable Non Applicable Hot Hours': 'Discomfortable Non Applicable Hot Hours (h)',
        'EMS:Discomfortable Non Applicable Cold Hours': 'Discomfortable Non Applicable Cold Hours (h)',
        'Zone Air Volume': 'Zone Air Volume (m3)',
        'Zone Floor Area': 'Zone Floor Area (m2)',
        'EMS:Ventilation Hours': 'Ventilation Hours (h)',
        f'AFN Zone Infiltration Volume [m3]({token})': 'AFN Zone Infiltration Volume (m3)',
        f'AFN Zone Infiltration Air Change Rate [ach]({token})': 'AFN Zone Infiltration Air Change Rate (ach)',
        f'AFN Zone Ventilation Volume [m3]({token})': 'AFN Zone Ventilation Volume (m3)',
        f'AFN Zone Ventilation Air Change Rate [ach]({token})': 'AFN Zone Ventilation Air Change Rate (ach)',
        f'Zone Operative Temperature [C]({token})': 'Zone Operative Temperature (°C)',
        'Zone Operative Temperature': 'Zone Operative Temperature (°C)',
        f'{pmv_index_columns.MEAN_AIR_TEMPERATURE} [C]({token})': f'{pmv_index_columns.MEAN_AIR_TEMPERATURE} (°C)',
        f'Zone Thermal Comfort CEN 15251 Adaptive Model Running Average Outdoor Air Temperature [C]({token})':
            'EN16798-1 Running mean outdoor temperature (°C)',
        f'Zone Thermal Comfort ASHRAE 55 Adaptive Model Running Average Outdoor Air Temperature [C]({token})':
            'ASHRAE 55 Running mean outdoor temperature (°C)',
        'AHST_Sch': 'AHST_Sch',
        'ACST_Sch': 'ACST_Sch',
        'VRF Heat Pump Cooling Electricity Energy': 'Cooling Energy Consumption',
        'VRF Heat Pump Heating Electricity Energy': 'Heating Energy Consumption',
        'Heating Coil Heating Rate': 'Heating Energy Demand',
        'Cooling Coil Total Cooling Rate': 'Cooling Energy Demand',
        'Zone Thermal Comfort Fanger Model PMV': 'PMV',
        'Zone Thermal Comfort Fanger Model PPD': 'PPD (%)',
        # The SET of Pierce and the cooling effect of ASHRAE 55 ('Block1:Zone1_SET_Pierce (°C)'...), the longer names
        # after the shorter ones that they contain
        **dict(sorted(indoor_adaptation.ENERGYPLUS_OUTPUTS.items(), key=lambda item: len(item[0]))),
    }
    of_the_model = {
        f'Environment:Site Outdoor Air Drybulb Temperature [C]({token})': 'Site Outdoor Air Drybulb Temperature (°C)',
        f'Environment:Site Wind Speed [m/s]({token})': 'Site Wind Speed (m/s)',
        f'Environment:Site Outdoor Air Relative Humidity [%]({token})': 'Site Outdoor Air Relative Humidity (%)',
        f'EMS:Comfort Temperature [C]({token})': 'Comfort Temperature (°C)',
        f'EMS:Adaptive Cooling Setpoint Temperature [C]({token})': 'Adaptive Cooling Setpoint Temperature (°C)',
        f'EMS:Adaptive Heating Setpoint Temperature [C]({token})': 'Adaptive Heating Setpoint Temperature (°C)',
        f'EMS:Adaptive Cooling Setpoint Temperature_No Tolerance [C]({token})':
            'Adaptive Cooling Setpoint Temperature_No Tolerance (°C)',
        f'EMS:Adaptive Heating Setpoint Temperature_No Tolerance [C]({token})':
            'Adaptive Heating Setpoint Temperature_No Tolerance (°C)',
        f'EMS:Ventilation Setpoint Temperature [C]({token})': 'Ventilation Setpoint Temperature (°C)',
        f'EMS:Minimum Outdoor Temperature for ventilation [C]({token})':
            'Minimum Outdoor Temperature for ventilation (°C)',
        'Whole Building:Facility Total HVAC Electricity Demand Rate':
            'Whole Building Facility Total HVAC Electricity Demand Rate',
    }
    of_blocks = {
        'VRF Heat Pump Cooling Electricity Energy': 'Cooling Energy Consumption',
        'VRF Heat Pump Heating Electricity Energy': 'Heating Energy Consumption',
        'Heating Coil Heating Rate': 'Heating Energy Demand',
        'Cooling Coil Total Cooling Rate': 'Cooling Energy Demand',
    }

    renamed = {}
    for column in df.columns:
        if '(summed)' in column or '(mean)' in column:
            continue
        with_units = units_of(column)
        for part, name in of_zones.items():
            if part.upper() in column.upper():
                zone = zones.zone_of(column)
                if zone in zones.occupied:
                    renamed[column] = f'{zone}_{name}{with_units}'
    for column in df.columns:
        if '(SUMMED)' in column or '(mean)' in column:
            continue
        with_units = units_of(column)
        for part, name in of_the_model.items():
            if part.upper() in column.upper():
                renamed[column] = f'{name}{with_units}'
    for column in df.columns:
        for part, name in of_blocks.items():
            group = _group_of(column, zones.blocks)
            if group is not None and column.startswith(f'{group}_Total_{part}'):
                for value in ('(summed)', '(mean)'):
                    if value in column:
                        renamed[column] = f'{group}_Total_{name} {units} {value}'
    # The outputs of the zones of the setpoints based on the PMV ('EMS:APMV_BLOCK1:ZONE1 [](HOURLY)' is
    # 'Block1:Zone1_aPMV'), and the optional outputs of the ACCIS ('EMS:ATHB_PMV_BLOCK1:ZONE1 [](HOURLY)' is
    # 'Block1:Zone1_ATHB_PMV', and 'EMS:TOUT_METRIC [C](HOURLY)' is 'Tout_metric (°C)')
    for found in (pmv_index_columns.zone_columns(df.columns, zones.zone_of, zones.occupied),
                  optional_output_columns.zone_columns(df.columns, zones.zone_of, zones.occupied)):
        renamed.update({column: f'{zone}_{name}' for column, (zone, name, _) in found.items()})
    renamed.update(optional_output_columns.other_columns(df.columns))

    # The energy of a zone is that of all its coils or units (the heating coil of a heat pump and the supplementary
    # one, for instance), in one column
    same_name = {}
    for column, name in renamed.items():
        if units_of(name):
            same_name.setdefault(name, []).append(column)
    several = [columns for columns in same_name.values() if len(columns) > 1]
    if several:
        df = df.assign(**{columns[0]: _sum_of(df, columns) for columns in several})
        df = df.drop(columns=[column for columns in several for column in columns[1:]])
    return df.rename(columns=renamed)


def variables_to_gather(frequency: str, split_epw_names: bool) -> list:
    """The columns of a table whose values tell its simulations and rows apart: the fields of the names of the
    simulations (those of the EPW instead of 'EPW' with ``split_epw_names``) and the parts of the dates."""
    variables = list(NAME_COLUMNS)
    if split_epw_names:
        variables.remove('EPW')
        variables.extend(EPW_COLUMNS)
    variables.extend({'monthly': ['Month'], 'daily': ['Month', 'Day'],
                      'hourly': ['Month', 'Day', 'Hour']}.get(frequency, []))
    return variables
