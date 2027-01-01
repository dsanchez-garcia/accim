# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""Functions that edit EnergyPlus models (IDF objects of eppy or besos, or IDF files)."""

import warnings
from datetime import date
from typing import Any, Dict, List, Literal, Optional, Tuple

from unidecode import unidecode

from accim._stack_level import find_stack_level
from accim.utils.people import get_people_objects

__all__ = [
    'amend_idf_version_from_dsb',
    'convert_standard_to_comfort_thermostats',
    'get_available_fields',
    'inspect_thermostat_objects',
    'modify_timesteps',
    'modify_timesteps_path',
    'reduce_runtime',
    'remove_accents',
    'remove_accents_in_idf',
    'set_occupancy_to_always',
    'set_occupancy_to_always_path',
    'set_operative_temp_control',
    'transform_ddmm_to_int',
]

#: The IDF object of a model (eppy or besos)
IDF = Any

#: The numbers of timesteps per hour that EnergyPlus allows (those that divide 60)
TIMESTEPS_PER_HOUR = (1, 2, 3, 4, 5, 6, 10, 12, 15, 20, 30, 60)


def modify_timesteps(idf_object: IDF, timesteps: int) -> IDF:
    """
    Modifies the timesteps of the idf object.

    :param idf_object: the IDF class from besos or eppy
    :type idf_object: IDF
    :param timesteps: The number of timesteps.
        Allowable values include 1, 2, 3, 4, 5, 6, 10, 12, 15, 20, 30, and 60
    :type timesteps: int
    """
    if timesteps not in TIMESTEPS_PER_HOUR:
        raise ValueError(f'{timesteps} not in allowable values: 1, 2, 3, 4, 5, 6, 10, 12, 15, 20, 30, and 60')
    obj_timestep = [i for i in idf_object.idfobjects['Timestep']][0]
    timestep_prev = obj_timestep.Number_of_Timesteps_per_Hour
    obj_timestep.Number_of_Timesteps_per_Hour = timesteps
    print(f'Number of Timesteps per Hour was previously set to '
          f'{timestep_prev}, and it has been modified to {timesteps}.')


def modify_timesteps_path(idfpath: str, timesteps: int, idf_writer: str = 'eppy_units_table'):
    """
    Modifies the timesteps of the idf.

    :param idfpath: the path to the idf
    :type idfpath: str
    :param timesteps: The number of timesteps.
        Allowable values include 1, 2, 3, 4, 5, 6, 10, 12, 15, 20, 30, and 60
    :type timesteps: int
    :param idf_writer: How eppy saves the file (since accim 1.2.0): 'eppy_units_table' (the default), with the units of
        the fields read from a table, which with eppy 0.6 writes the same file in a fraction of the time
        (:func:`accim.sim.accis.units_from_table`), or 'eppy', eppy as it is.
    :type idf_writer: str
    """
    from accim.sim.accis import load_idf, numbers_with_all_digits, units_from_table
    building = load_idf(idfpath)
    modify_timesteps(idf_object=building, timesteps=timesteps)
    # With all the digits of the numbers of the model (eppy writes those wider than 18 characters with 7)
    with numbers_with_all_digits(), units_from_table(idf_writer):
        building.save()


def set_occupancy_to_always(idf_object: IDF) -> IDF:
    """
    Sets the occupancy to always occupied for all zones with people object
    (People objects, and the People:Instance objects of EnergyPlus 26.2), with the schedule 'On 24/7', which is added
    if the model has none of that name (:func:`accim.sim.hvac.schedules.give_schedule`: with a warning if that of the
    model is not always 1).

    :param idf_object: the IDF class from besos or eppy
    :type idf_object: IDF
    """
    from accim.sim.hvac.schedules import give_schedule

    if not give_schedule(idf_object, 'On 24/7', 'Through: 12/31', 'For: AllDays', 'Until: 24:00', '1'):
        print('On 24/7 schedule was already in the model.')

    obj_ppl = get_people_objects(idf_object)
    for ppl in obj_ppl:
        ppl.Number_of_People_Schedule_Name = 'On 24/7'
        print(f'{ppl.Name} Number of People Schedule Name has been set to always occupied.')


def set_occupancy_to_always_path(idfpath: str, idf_writer: str = 'eppy_units_table'):
    """
    Sets the occupancy to always occupied for all zones with people object.

    :param idfpath: the path to the idf
    :type idfpath: str
    :param idf_writer: How eppy saves the file (since accim 1.2.0): 'eppy_units_table' (the default), with the units of
        the fields read from a table, which with eppy 0.6 writes the same file in a fraction of the time
        (:func:`accim.sim.accis.units_from_table`), or 'eppy', eppy as it is.
    :type idf_writer: str
    """
    from accim.sim.accis import load_idf, numbers_with_all_digits, units_from_table
    building = load_idf(idfpath)
    set_occupancy_to_always(idf_object=building)
    # With all the digits of the numbers of the model (eppy writes those wider than 18 characters with 7)
    with numbers_with_all_digits(), units_from_table(idf_writer):
        building.save()


def _year(run_period, field: str) -> Optional[int]:
    """The year in a field of a RunPeriod object, or None if it is blank."""
    text = str(getattr(run_period, field, '')).strip()
    return int(float(text)) if text else None


def _end_year(run_period, begin: Tuple[int, int], end: Tuple[int, int]) -> Optional[int]:
    """The year in which a RunPeriod object ends if it goes from a date to another one, (month, day): the first time
    that the second one comes, in its Begin Year or in the next one. None if it has no Begin Year.

    :raises ValueError: If one of them is not a date of its year.
    """
    given = _year(run_period, 'Begin_Year')
    # Without it, EnergyPlus takes a year that is not a leap year, unless the period begins on 29 February
    begin_year = given or (2004 if begin == (2, 29) else 2001)
    end_year = begin_year + (end < begin)
    for side, year, (month, day) in (('begin', begin_year, begin), ('end', end_year, end)):
        try:
            date(year, month, day)
        except ValueError:
            why = 'there is no such day'
            if (month, day) == (2, 29):
                why = 'it needs a leap year, and the RunPeriod object of the model has '
                why += 'no Begin Year' if given is None else f'the Begin Year {given}'
            raise ValueError(f'The run period cannot {side} on {day}/{month} (day/month): {why}.') from None
    return None if given is None else end_year


def reduce_runtime(
        idf_object: IDF,
        minimal_shadowing: bool = True,
        shading_calculation_update_frequency: int = 20,
        maximum_figures_in_shadow_overlap_calculations: int = 200,
        timesteps: int = 6,
        runperiod_begin_month: int = 1,
        runperiod_begin_day_of_month: int = 1,
        runperiod_end_month: int = 1,
        runperiod_end_day_of_month: int = 1,
) -> IDF:
    """
    Modifies the idf to reduce the simulation runtime.

    The run period (the first RunPeriod object) ends the first time that its end date comes, so it takes a year at most:
    from 30 December to 2 January, 4 days. It begins in the Begin Year of the object, and its End Year, if it has one,
    becomes that one or the next. Until 2026-12-31 the End Year stayed as it was: EnergyPlus stopped with that period if
    the two years were the same, and simulated all the years between them if they were not. Without a Begin Year,
    EnergyPlus chooses the years. If it treats the weather as actual, the weather file must have the days of those
    years.

    :param idf_object:
    :param minimal_shadowing: True or False. If True, applies minimal shadowing setting.
    :param shading_calculation_update_frequency: An integer. Sets the intervals for the shading calculation update
    :param maximum_figures_in_shadow_overlap_calculations: An integer.
        Applies the number to the maximum figures in shadow overlap calculations.
    :param timesteps: An integer. Sets the number of timesteps per hour: 2, 3, 4, 5, 6, 10, 12, 15, 20, 30 or 60
        (EnergyPlus needs a number that divides 60).
    :param runperiod_begin_day_of_month: the day of the month to start the simulation
    :param runperiod_begin_month: the month to start the simulation
    :param runperiod_end_day_of_month: the day of the month to end the simulation
    :param runperiod_end_month: the month to end the simulation
    :raises ValueError: Before anything changes, if an argument is out of its range, or if the run period would begin or
        end on a day that does not exist (such as 29 February, if its year is not a leap year).
    """
    if shading_calculation_update_frequency < 1 or shading_calculation_update_frequency > 365:
        raise ValueError('shading_calculation_update_frequency cannot be smaller than 1 or larger than 365')
    if timesteps not in TIMESTEPS_PER_HOUR or timesteps < 2:
        raise ValueError(f'timesteps cannot be {timesteps}: it must be 2, 3, 4, 5, 6, 10, 12, 15, 20, 30 or 60 '
                         f'(EnergyPlus needs a number of timesteps per hour that divides 60)')
    runperiod_obj = [i for i in idf_object.idfobjects['Runperiod']][0]
    end_year = _end_year(runperiod_obj, (int(runperiod_begin_month), int(runperiod_begin_day_of_month)),
                         (int(runperiod_end_month), int(runperiod_end_day_of_month)))

    if minimal_shadowing:
        obj_building = [i for i in idf_object.idfobjects['Building']][0]
        if obj_building.Solar_Distribution == 'MinimalShadowing':
            print('Solar distribution is already set to MinimalShadowing, therefore no action has been performed.')
        else:
            obj_building.Solar_Distribution = 'MinimalShadowing'
            print('Solar distribution has been set to MinimalShadowing.')

    runperiod_obj.Begin_Month = runperiod_begin_month
    runperiod_obj.Begin_Day_of_Month = runperiod_begin_day_of_month
    runperiod_obj.End_Month = runperiod_end_month
    runperiod_obj.End_Day_of_Month = runperiod_end_day_of_month
    end_year_prev = _year(runperiod_obj, 'End_Year')
    # (if it is blank, EnergyPlus takes the same one; and it does not take one without the Begin Year)
    if end_year_prev not in (None, end_year):
        runperiod_obj.End_Year = '' if end_year is None else end_year
        print(f'End Year of the run period was previously set to {end_year_prev}, and it has been modified to '
              f'{end_year or "blank"}.')

    try:
        obj_shadowcalc = [i for i in idf_object.idfobjects['ShadowCalculation']][0]
        shadowcalc_freq_prev = obj_shadowcalc.Shading_Calculation_Update_Frequency
        obj_shadowcalc.Shading_Calculation_Update_Frequency = shading_calculation_update_frequency
        print(f'Shading Calculation Update Frequency was previously set to '
              f'{shadowcalc_freq_prev} days, and it has been modified to {shading_calculation_update_frequency} days.')
        shadowcalc_maxfigs_prev = obj_shadowcalc.Maximum_Figures_in_Shadow_Overlap_Calculations
        obj_shadowcalc.Maximum_Figures_in_Shadow_Overlap_Calculations = maximum_figures_in_shadow_overlap_calculations
        print(f'Maximum Figures in Shadow Overlap Calculations was previously set to '
              f'{shadowcalc_maxfigs_prev}, and it has been modified to {maximum_figures_in_shadow_overlap_calculations}.')
    except IndexError:
        print('There was no ShadowCalculation object. Therefore it has not been simplified.')

    obj_timestep = [i for i in idf_object.idfobjects['Timestep']][0]
    timestep_prev = obj_timestep.Number_of_Timesteps_per_Hour
    obj_timestep.Number_of_Timesteps_per_Hour = timesteps
    print(f'Number of Timesteps per Hour was previously set to '
          f'{timestep_prev}, and it has been modified to {timesteps}.')


def amend_idf_version_from_dsb(file_path: str):
    """
    Amends the idf version of the Designbuilder-sourced idf file, for Designbuilder v7.X.
    Replaces the string 'Version, 9.4.0.002' with 'Version, 9.4'.
    The rest of the file (its encoding and line endings) does not change.

    :param file_path: the path to the idf
    :type file_path: str
    """
    pattern = b'Version, 9.4.0.002'
    subst = b'Version, 9.4'

    # As bytes, since the encoding of the file is not known
    with open(file_path, 'rb') as file:
        data = file.read()
    if pattern in data:
        with open(file_path, 'wb') as file:
            file.write(data.replace(pattern, subst))


def transform_ddmm_to_int(string_date: str) -> int:
    """
    This function converts a date string in the format "dd/mm" to the day of the year as an integer.

    :param string_date: A string representing the date in format "dd/mm"
    :return: The day of the year as an integer
    :rtype: int
    """
    num_date = list(int(num) for num in string_date.split('/'))
    from datetime import date
    day_of_year = date(2007, num_date[1], num_date[0]).timetuple().tm_yday
    return day_of_year


def remove_accents(input_str: str) -> str:
    return unidecode(input_str)


def remove_accents_in_idf(idf_path: str):
    """
    Replaces all letters with accent with the same letter without accent.
    The file can be in UTF-8, or in the encoding of Windows or Latin-1 (as eppy and DesignBuilder save it); it is
    written in ASCII, which is also UTF-8, with the same line endings.

    :type idf_path: str
    """
    with open(idf_path, 'rb') as file:
        data = file.read()
    for encoding in ('utf-8', 'cp1252', 'latin-1'):
        try:
            content = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue

    content_without_accents = remove_accents(content)

    # newline='' keeps the line endings of the file
    with open(idf_path, 'w', encoding='utf-8', newline='') as file:
        file.write(content_without_accents)


def get_available_fields(
        idf_instance: IDF,
        object_name: str,
        source: Literal['idd', 'idf'] = 'idd',
        separator: str = '_'
) -> List[str]:
    """
    Retrieves the available fields for an EnergyPlus object using an eppy IDF instance.
    It automatically removes colons (':') from field names.

    Args:
        idf_instance (IDF): The eppy IDF class instance (e.g., from besos.get_building()).
        object_name (str): The type of the object (e.g., 'Zone', 'Material').
        source (str, optional): The source of the field definitions.

            - 'idd': (Default) Extracts the full schema from the EnergyPlus dictionary.
            - 'idf': Extracts fields from the first existing instance in the model.
        separator (str, optional): Character to replace spaces with. Default is '_'.
                                   If " " is passed, the original spaces are kept.

    Returns:
        List[str]: A list of formatted field names. Returns an empty list if an error occurs.

    Raises:
        ValueError: If 'source' is not 'idd' or 'idf'.
    """

    # 1. Normalize object name to uppercase (eppy internal format)
    obj_upper = object_name.upper()
    raw_fields: List[str] = []

    # --- CASE 1: Extract from IDD (Theoretical Schema) ---
    if source == 'idd':
        # Check if the object TYPE exists in the EnergyPlus dictionary
        if obj_upper in idf_instance.model.dtls:
            idx = idf_instance.model.dtls.index(obj_upper)
            raw_info = idf_instance.idd_info[idx]
            # Extract only the items that are fields
            raw_fields = [item['field'][0] for item in raw_info if 'field' in item]
        else:
            warnings.warn(f"Object type '{object_name}' not found in the loaded IDD.", stacklevel=find_stack_level())
            return []

    # --- CASE 2: Extract from IDF (Existing Instance) ---
    elif source == 'idf':
        # Check if there are any created objects of this type
        try:
            objects = idf_instance.idfobjects[obj_upper]
        except KeyError:
            warnings.warn(f"Object type '{object_name}' not found in the loaded IDD.", stacklevel=find_stack_level())
            return []

        if len(objects) > 0:
            # Take the first object to extract its fields
            raw_fields = objects[0].fieldnames
        else:
            warnings.warn(f"No instances of '{object_name}' found in the current IDF model.",
                          stacklevel=find_stack_level())
            return []

    else:
        raise ValueError("Parameter 'source' must be either 'idd' or 'idf'.")

    # --- FINAL FORMATTING ---
    formatted_fields: List[str] = []

    for field in raw_fields:
        # 1. Remove colons (e.g., 'Output:Variable' -> 'OutputVariable')
        clean_field = field.replace(":", "")

        # 2. Replace spaces with the specified separator
        if separator != " ":
            clean_field = clean_field.replace(" ", separator)

        formatted_fields.append(clean_field)

    return formatted_fields


def convert_standard_to_comfort_thermostats(
        idf: IDF,
        pmv_heating_schedule_name: str,
        pmv_cooling_schedule_name: str,
        comfort_control_type_schedule_name: str
) -> List[str]:
    """
    Replaces the dual setpoint thermostats of a model with thermal comfort (Fanger) thermostats, which control the PMV
    of the occupants of each zone between two schedules.

    Each ZoneControl:Thermostat object whose first control is a ThermostatSetpoint:DualSetpoint object is replaced
    with a ZoneControl:Thermostat:ThermalComfort object of the same zone or ZoneList, with the average PMV of its
    occupants and a ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint object of its own. The operative temperature
    and humidity controls of the old thermostat go with it, and its dual setpoint object too if no other thermostat
    uses it; the setpoint temperatures of the model are not used any more. The People objects of those zones get the
    Fanger model (:func:`accim.sim.people.add_thermal_comfort_model`), with which EnergyPlus calculates the PMV from
    their activity level, work efficiency, clothing insulation and air velocity schedules.

    These thermostats stay as they are, with a warning: those whose first control is another object (a single heating
    or cooling setpoint, or a dual setpoint that is their second control or a later one), those of zones without
    occupants, which EnergyPlus cannot control with the PMV, and those of zones that already have a thermal comfort
    thermostat. The setpoints based on the PMV of :mod:`accim.sim.apmv` replace the thermostats by themselves: they do
    not need this function.

    In a model of EnergyPlus 22.2 or later with several zones that have several groups of occupants each, the
    thermostats of those zones follow the PMV of one group, with a warning: EnergyPlus calculates their average wrongly
    (:mod:`accim.sim.hvac.comfort_averages`).

    Since 2026-12-26 (accim 1.2.0): until then it stopped with a TypeError in any model with one of those thermostats.

    Args:
        idf (IDF): The IDF model object (eppy or besos).
        pmv_heating_schedule_name (str): Name of the Schedule defining the PMV lower limit for heating.
        pmv_cooling_schedule_name (str): Name of the Schedule defining the PMV upper limit for cooling.
        comfort_control_type_schedule_name (str): Name of the Schedule that defines the control type (4 for the
            Fanger dual setpoint, 0 for no thermal comfort control). A warning names those of the three schedules
            that the model does not have yet, which EnergyPlus needs.

    Returns:
        List[str]: The names of the zones whose thermostats were replaced (those of a ZoneList, one by one).

    Raises:
        ValueError: Before changing the model, if a zone of the model has ``hvac_off_with_windows_open``, or
            ``mixed_mode_control='rule'``, of the ACCIS, which act through its setpoint temperatures: a thermal comfort
            thermostat does not follow them (:mod:`accim.sim.ems.thermal_comfort_zones`; since 2026-12-26); if a
            DemandManager:Thermostats object names one of the thermostats, with which EnergyPlus would stop; if the
            occupants of a zone have the dynamic clothing model of ASHRAE 55, with which it would stop too; or if a
            People object has no empty field for the Fanger model.
    """
    from accim.sim.ems.thermal_comfort_zones import (
        check_dynamic_clothing,
        check_thermostats,
        zones_with_dynamic_clothing,
    )
    from accim.sim.hvac.comfort_averages import follow_one_group
    from accim.sim.hvac.thermostats import (
        COMFORT_THERMOSTAT, FANGER_DUAL_SETPOINT, THERMOSTAT, give_idle_thermostats, is_idle_thermostat, objects,
        zone_lists, zones_of,
    )
    from accim.sim.people import add_thermal_comfort_model
    from accim.sim.pmv_index import _check_replaced_thermostats, _remove_thermostat
    from accim.sim.targets import resolve_targets

    check_thermostats(idf, 'convert_standard_to_comfort_thermostats()')
    check_dynamic_clothing('convert_standard_to_comfort_thermostats()', zones_with_dynamic_clothing(idf))

    dual_setpoint = 'ThermostatSetpoint:DualSetpoint'

    def key(name) -> str:
        return str(name).strip().upper()

    lists = zone_lists(idf)
    occupied = {key(target.zone_name) for target in resolve_targets(idf)}
    with_comfort = {key(zone) for thermostat in objects(idf, COMFORT_THERMOSTAT)
                    for zone in zones_of(thermostat, lists)}
    chosen, without_occupants, already, other_controls = [], [], [], []
    for thermostat in objects(idf, THERMOSTAT):
        if is_idle_thermostat(thermostat):
            continue
        if key(thermostat.Control_1_Object_Type) != dual_setpoint.upper():
            other_controls.append(str(thermostat.Name))
            continue
        zones = zones_of(thermostat, lists)
        if any(key(zone) in with_comfort for zone in zones):
            already.append(str(thermostat.Name))
        elif any(key(zone) not in occupied for zone in zones):
            without_occupants.append(str(thermostat.Name))
        else:
            chosen.append(thermostat)
    if other_controls:
        warnings.warn(f'The thermostats {other_controls} have not been replaced: their first control is not a '
                      f'{dual_setpoint} object.', UserWarning, stacklevel=find_stack_level())
    if already:
        warnings.warn(f'The thermostats {already} have not been replaced: their zones already have a thermal comfort '
                      f'thermostat, and EnergyPlus stops with two in a zone.', UserWarning,
                      stacklevel=find_stack_level())
    if without_occupants:
        warnings.warn(f'The thermostats {without_occupants} have not been replaced: they have zones without '
                      f'occupants (People objects), whose PMV EnergyPlus cannot calculate.', UserWarning,
                      stacklevel=find_stack_level())
    if not chosen:
        return []

    # Before anything changes in the model, what cannot be done
    _check_replaced_thermostats(idf, chosen, 'convert_standard_to_comfort_thermostats() replaces')
    converted_zones = [zone for thermostat in chosen for zone in zones_of(thermostat, lists)]
    # Not the occupants of the other zones, whose People objects may lack the schedules of the model
    add_thermal_comfort_model(idf, 'Fanger', zones=converted_zones)

    schedules = {key(schedule.Name) for object_type in idf.idfobjects if object_type.upper().startswith('SCHEDULE:')
                 for schedule in idf.idfobjects[object_type] if 'Name' in schedule.fieldnames}
    missing = [name for name in dict.fromkeys((pmv_heating_schedule_name, pmv_cooling_schedule_name,
                                               comfort_control_type_schedule_name)) if key(name) not in schedules]
    if missing:
        warnings.warn(f'The model has not the schedules {missing} of the thermal comfort thermostats: add them '
                      f'before simulating it, or EnergyPlus stops.', UserWarning, stacklevel=find_stack_level())

    def free_name(object_type: str, name: str) -> str:
        used = {key(obj.Name) for obj in objects(idf, object_type)}
        found, number = name, 1
        while key(found) in used:
            number += 1
            found = f'{name} {number}'
        return found

    replaced_setpoints = set()
    for thermostat in chosen:
        zone_name = str(thermostat.Zone_or_ZoneList_Name).strip()
        replaced_setpoints.add(key(thermostat.Control_1_Name))
        setpoint_name = free_name(FANGER_DUAL_SETPOINT, f'Fanger Setpoint {zone_name}')
        idf.newidfobject(
            FANGER_DUAL_SETPOINT,
            Name=setpoint_name,
            Fanger_Thermal_Comfort_Heating_Schedule_Name=pmv_heating_schedule_name,
            Fanger_Thermal_Comfort_Cooling_Schedule_Name=pmv_cooling_schedule_name
        )
        idf.newidfobject(
            COMFORT_THERMOSTAT,
            Name=free_name(COMFORT_THERMOSTAT, f'Comfort Control {zone_name}'),
            Zone_or_ZoneList_Name=zone_name,
            Averaging_Method='PeopleAverage',
            Specific_People_Name='',
            Minimum_DryBulb_Temperature_Setpoint=12.0,
            Maximum_DryBulb_Temperature_Setpoint=40.0,
            Thermal_Comfort_Control_Type_Schedule_Name=comfort_control_type_schedule_name,
            Thermal_Comfort_Control_1_Object_Type=FANGER_DUAL_SETPOINT,
            Thermal_Comfort_Control_1_Name=setpoint_name
        )
        _remove_thermostat(idf, thermostat, zone_name, verbose=False)
    follow_one_group(idf)

    # The dual setpoint objects that no other thermostat uses, in any of its controls
    used = {key(value) for thermostat in objects(idf, THERMOSTAT) for value in thermostat.fieldvalues[4:]}
    for setpoint in objects(idf, dual_setpoint):
        if key(setpoint.Name) in replaced_setpoints - used:
            idf.removeidfobject(setpoint)
    # The other thermostats can have an operative temperature control, with which EnergyPlus 25.1 stops at random if
    # a zone with HVAC equipment has no ZoneControl:Thermostat object
    give_idle_thermostats(idf)

    return converted_zones


def inspect_thermostat_objects(idf: IDF) -> Dict[str, List[Dict[str, Any]]]:
    """
    Inspects and retrieves key data from thermostat and setpoint objects in the IDF.

    Target Objects:

      1. ZoneControl:Thermostat
      2. ZoneControl:Thermostat:ThermalComfort
      3. ThermostatSetpoint:DualSetpoint
      4. ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint

    Args:
        idf (IDF): The BESOS IDF model object.

    Returns:
        Dict[str, List[Dict[str, Any]]]: A dictionary where keys are the IDF Object Types
                                         and values are lists of dictionaries containing
                                         the properties of each instance found.
    """

    # Define the specific types we want to inspect
    target_types = [
        'Zone',
        'Space',
        'ZoneList',
        'SpaceList',
        'ZoneControl:Thermostat',
        'ZoneControl:Thermostat:ThermalComfort',
        'ThermostatSetpoint:DualSetpoint',
        'ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint'
    ]

    inspection_results = {}

    for obj_type in target_types:
        # Eppy keys are uppercase
        idf_objs = [i for i in idf.idfobjects[obj_type.upper()]]

        inspection_results.update({obj_type: idf_objs})
        # fields = get_available_fields(idf_instance=idf, object_name=obj_type)

        # Initialize list for this type
        # obj_list = []
        #
        # for obj in idf_objs:
        #     # Basic info common to all
        #     data = {'Name': obj.Name}
        #
        #
        #
        #
        #     # Extract specific fields based on the type for better readability
        #     if obj_type == 'ZoneControl:Thermostat':
        #         data['Zone'] = obj.Zone_or_ZoneList_Name
        #         data['Control_Type'] = obj.Control_1_Object_Type
        #         data['Control_Name'] = obj.Control_1_Name
        #
        #     elif obj_type == 'ZoneControl:Thermostat:ThermalComfort':
        #         data['Zone'] = obj.Zone_or_ZoneList_Name
        #         data['Control_Type'] = obj.Thermal_Comfort_Control_1_Object_Type
        #         data['Control_Name'] = obj.Thermal_Comfort_Control_1_Name
        #         data['Avg_Method'] = obj.Averaging_Method
        #
        #     elif obj_type == 'ThermostatSetpoint:DualSetpoint':
        #         data['Heating_Sch'] = obj.Heating_Setpoint_Temperature_Schedule_Name
        #         data['Cooling_Sch'] = obj.Cooling_Setpoint_Temperature_Schedule_Name
        #
        #     elif obj_type == 'ThermostatSetpoint:ThermalComfort:Fanger:DualSetpoint':
        #         data['PMV_Heating_Sch'] = obj.Fanger_Thermal_Comfort_Heating_Schedule_Name
        #         data['PMV_Cooling_Sch'] = obj.Fanger_Thermal_Comfort_Cooling_Schedule_Name
        #         data['Temp_Heating_Sch'] = obj.Heating_Setpoint_Temperature_Schedule_Name
        #         data['Temp_Cooling_Sch'] = obj.Cooling_Setpoint_Temperature_Schedule_Name
        #
        #     obj_list.append(data)
        #
        # # Store in master dictionary
        # inspection_results[obj_type] = obj_list

    return inspection_results


def set_operative_temp_control(idf_path: str = None, idf_object=None, idf_writer: str = 'eppy_units_table'):
    """
    Sets the thermostat control to operative temperature for all ZoneControl:Thermostat objects.
    You can provide either the path to the IDF file or the eppy/besos IDF object.

    The zones with HVAC equipment and without a ZoneControl:Thermostat object get one that controls nothing, since
    EnergyPlus 25.1 stops at random with the operative temperature control of the others
    (:func:`accim.sim.hvac.thermostats.give_idle_thermostats`, since 2026-12-26).

    :param idf_path: Path to the IDF file.
    :param idf_object: eppy or besos IDF object.
    :param idf_writer: With ``idf_path``, how eppy saves the file (since accim 1.2.0): 'eppy_units_table' (the
        default), with the units of the fields read from a table, which with eppy 0.6 writes the same file in a
        fraction of the time (:func:`accim.sim.accis.units_from_table`), or 'eppy', eppy as it is.
    :return: The modified IDF object if idf_object was provided, otherwise None.
    """
    if idf_path is None and idf_object is None:
        raise ValueError("Either idf_path or idf_object must be provided.")

    if idf_path is not None:
        from accim.sim.accis import load_idf
        building = load_idf(idf_path)
    else:
        building = idf_object

    from accim.sim.hvac.thermostats import give_idle_thermostats, is_idle_thermostat

    thermostats = [i for i in building.idfobjects['ZoneControl:Thermostat'] if not is_idle_thermostat(i)]

    if not thermostats:
        print("No ZoneControl:Thermostat objects found in the IDF.")

    for t in thermostats:
        t_name = t.Name
        op_temps = [op for op in building.idfobjects['ZoneControl:Thermostat:OperativeTemperature'] 
                    if op.Thermostat_Name == t_name]

        if not op_temps:
            building.newidfobject(
                key='ZoneControl:Thermostat:OperativeTemperature',
                Thermostat_Name=t_name,
                Radiative_Fraction_Input_Mode='Constant',
                Fixed_Radiative_Fraction=0.5
            )
            print(f"Added ZoneControl:Thermostat:OperativeTemperature for {t_name}")
        else:
            print(f"ZoneControl:Thermostat:OperativeTemperature already exists for {t_name}")
    give_idle_thermostats(building)

    if idf_path is not None:
        from accim.sim.accis import numbers_with_all_digits, units_from_table

        # With all the digits of the numbers of the model (eppy writes those wider than 18 characters with 7)
        with numbers_with_all_digits(), units_from_table(idf_writer):
            building.save()
        return None
    else:
        return building
