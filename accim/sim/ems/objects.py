# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""EMS variables, sensors, actuators and output variables of ACCIS."""

import re
from typing import Iterable

from accim.sim.ems.design_day_mean import VARIABLES as DESIGN_DAY_MEAN_VARIABLES
from accim.sim.ems.own_names import taken_names
from accim.sim.ems.programs import add_program, zone_variables
from accim.sim.ems.static_setpoints import set_static_setpoint_variables
from accim.sim.hvac.schedules import DESIGN_DAY_SCHEDULE, add_design_day_schedule, find_schedule
from accim.sim.model import AccimModel
from accim.sim.targets import begins_as_ems_name, sanitize_ems_name

__all__ = [
    'ZONE_OUTPUT_VARIABLES',
    'ZONE_SETPOINT_OUTPUT_VARIABLES',
    'add_actuators',
    'add_building_averages',
    'add_design_day_sensor',
    'add_global_variables',
    'add_internal_variables',
    'add_output_variables',
    'add_sensor',
    'add_sensors',
    'remove_building_averages',
    'remove_ems_objects',
]

#: EMS output variables of the whole model: name -> (EMS variable, units). Averaged at each zone timestep.
_AVERAGED_OUTPUT_VARIABLES = {
    'Comfort Temperature': ('ComfTemp', 'C'),
    'Adaptive Cooling Setpoint Temperature': ('roundedACST', 'C'),
    'Adaptive Heating Setpoint Temperature': ('roundedAHST', 'C'),
    'Adaptive Cooling Setpoint Temperature_No Tolerance': ('ACSTnoTol', 'C'),
    'Adaptive Heating Setpoint Temperature_No Tolerance': ('AHSTnoTol', 'C'),
    'z_test_ComfStand': ('ComfStand', 'NA'),
    'z_test_ACSTaul': ('ACSTaul', 'C'),
    'z_test_ACSTall': ('ACSTall', 'C'),
    'z_test_AHSTaul': ('AHSTaul', 'C'),
    'z_test_AHSTall': ('AHSTall', 'C'),
    'z_test_CAT': ('CAT', 'C'),
    'z_test_ACSToffset': ('ACSToffset', 'C'),
    'z_test_AHSToffset': ('AHSToffset', 'C'),
    'z_test_ComfMod': ('ComfMod', 'NA'),
    'z_test_ACSTtol': ('ACSTtol', 'C'),
    'z_test_SetpointAcc': ('SetpointAcc', 'NA'),
    'z_test_CustAST_m': ('m', 'NA'),
    'z_test_CustAST_n': ('n', 'NA'),
    'z_test_AHSTtol': ('AHSTtol', 'C'),
}
_AVERAGED_OUTPUT_VARIABLES_MIXED_MODE = {
    'Ventilation Setpoint Temperature': ('VST', 'C'),
    'Minimum Outdoor Temperature for ventilation': ('MinOutTemp', 'C'),
    'Minimum Outdoor Temperature Difference for ventilation': ('MinTempDiffVOF', 'C'),
    'Maximum Outdoor Temperature Difference for ventilation': ('MaxTempDiffVOF', 'C'),
    'Multiplier for Ventilation Opening Factor': ('MultiplierVOF', ''),
}
#: EMS output variables of each zone: name prefix -> (EMS variable prefix, units, type of data). EnergyPlus gives the
#: Summed ones the sum of the timesteps of each hour, day... (the hours that the programs count), and the Averaged ones
#: their mean (the occupants, since 2026-12-29: their hourly sum was that of the timesteps of the hour).
ZONE_OUTPUT_VARIABLES = {
    'Comfortable Hours_No Applicability': ('ComfHoursNoApp', 'H', 'Summed'),
    'Comfortable Hours_Applicability': ('ComfHours', 'H', 'Summed'),
    'Occupied Comfortable Hours_No Applicability': ('OccComfHoursNoApp', 'H', 'Summed'),
    'Occupied Discomfortable Hours_No Applicability': ('OccDiscomfHoursNoApp', 'H', 'Summed'),
    'Occupied Hours': ('OccHours', 'H', 'Summed'),
    'Discomfortable Applicable Hot Hours': ('DiscomfAppHotHours', 'H', 'Summed'),
    'Discomfortable Applicable Cold Hours': ('DiscomfAppColdHours', 'H', 'Summed'),
    'Discomfortable Non Applicable Hot Hours': ('DiscomfNonAppHotHours', 'H', 'Summed'),
    'Discomfortable Non Applicable Cold Hours': ('DiscomfNonAppColdHours', 'H', 'Summed'),
    'Zone Floor Area': ('ZoneFloorArea', 'm2', 'Averaged'),
    'Zone Air Volume': ('ZoneAirVolume', 'm3', 'Averaged'),
    'People Occupant Count': ('Occ_count', '', 'Averaged'),
}
#: The setpoints of each zone, which can have its own arguments: name prefix -> (EMS variable prefix, units). The
#: outputs of the whole model with the same names (without '_<zone>') have the values of the last zone, the same as
#: those of every zone if all the zones have the same arguments.
ZONE_SETPOINT_OUTPUT_VARIABLES = {
    'Comfort Temperature': ('ComfTemp', 'C'),
    'Adaptive Cooling Setpoint Temperature': ('roundedACST', 'C'),
    'Adaptive Heating Setpoint Temperature': ('roundedAHST', 'C'),
    'Adaptive Cooling Setpoint Temperature_No Tolerance': ('ACSTnoTol', 'C'),
    'Adaptive Heating Setpoint Temperature_No Tolerance': ('AHSTnoTol', 'C'),
}
_ZONE_SETPOINT_OUTPUT_VARIABLES_MIXED_MODE = {
    'Ventilation Setpoint Temperature': ('VST', 'C'),
    'Minimum Outdoor Temperature for ventilation': ('MinOutTemp', 'C'),
}
_GLOBAL_VARIABLES = (
    'ACST', 'AHST', 'ACSTnoTol', 'AHSTnoTol', 'ComfStand', 'ACSTaul', 'ACSTall', 'AHSTaul', 'AHSTall', 'CAT',
    'ACSToffset', 'AHSToffset', 'ComfMod', 'ComfTemp', 'ACSTtol', 'AHSTtol', 'SetpointAcc', 'roundedACST',
    'roundedAHST', 'CoolSeasonStart', 'CoolSeasonEnd', 'm', 'n',
    # Set by SetAST_Master and read by the subprograms it runs
    'CoolingSeason',
    # Inputs of each zone (SetInputData_<zone>) read by ApplyCAT and SetAppLimits
    'CATcoolOffset', 'CATheatOffset', 'CustAST_ACSToffset', 'CustAST_AHSToffset', 'CustAST_ACSTaul', 'CustAST_ACSTall',
    'CustAST_AHSTaul', 'CustAST_AHSTall',
    # The mean outdoor temperature with which EnergyPlus sizes the systems (SetDesignDayMean)
    *DESIGN_DAY_MEAN_VARIABLES,
)
_ZONE_GLOBAL_VARIABLES = (
    'ComfHours', 'DiscomfAppHotHours', 'DiscomfAppColdHours', 'DiscomfNonAppHotHours', 'DiscomfNonAppColdHours',
    'ComfHoursNoApp', 'ZoneFloorArea', 'ZoneAirVolume', 'OccHours', 'OccComfHoursNoApp', 'OccDiscomfHoursNoApp',
) + zone_variables(mixed_mode=False)
_GLOBAL_VARIABLES_MIXED_MODE = (
    'VST', 'VSToffset', 'MaxWindSpeed', 'VentCtrl', 'HVACmode', 'MinOutTemp', 'MinOToffset', 'MaxTempDiffVOF',
    'MinTempDiffVOF', 'MultiplierVOF',
)
#: Variables of each zone in mixed mode only
_ZONE_GLOBAL_VARIABLES_MIXED_MODE = ('VentHours',) + zone_variables(mixed_mode=True)[len(zone_variables(False)):]
#: Variables of each zone whose building averages add_building_averages adds
_HOURS_TO_AVERAGE = ('ComfHours', 'DiscomfAppHotHours', 'DiscomfAppColdHours', 'DiscomfNonAppHotHours',
                     'DiscomfNonAppColdHours', 'ComfHoursNoApp', 'OccHours', 'OccComfHoursNoApp',
                     'OccDiscomfHoursNoApp', 'VentHours')
#: Outputs whose building averages add_building_averages adds:
#: output -> (sensor suffix, short name, units, type of data)
_OUTPUTS_TO_AVERAGE = {
    'Zone Operative Temperature': ('OpT', 'OpTemp', 'C', 'Averaged'),
    'AFN Zone Ventilation Air Change Rate': ('VentACR', 'VentACR', 'ach', 'Averaged'),
    'AFN Zone Infiltration Air Change Rate': ('InfACR', 'InfACR', 'ach', 'Averaged'),
}


def _add_output_variable(model: AccimModel, name: str, variable: str, data_type: str, units: str) -> None:
    """Add an EMS output variable unless the model has one with that name.

    If the one that the model has reports the same EMS variable with another type of data, it gets that of this
    version: People Occupant Count_<zone> is Summed in the models of the development versions of accim 1.2.0 before
    2026-12-29, which can get the ACCIS again."""
    output = model.idf.getobject('EnergyManagementSystem:OutputVariable', name)
    if output is not None:
        if (str(output.EMS_Variable_Name).strip().upper() == variable.upper()
                and str(output.Type_of_Data_in_Variable).strip().upper() != data_type.upper()):
            output.Type_of_Data_in_Variable = data_type
            model.log(f'Changed - {name} Output Variable is {data_type}')
            return
        model.log(f'Not added - {name} Output Variable')
        return
    model.idf.newidfobject('EnergyManagementSystem:OutputVariable', Name=name, EMS_Variable_Name=variable,
                           Type_of_Data_in_Variable=data_type, Update_Frequency='ZoneTimestep',
                           EMS_Program_or_Subroutine_Name='', Units=units)
    model.log(f'Added - {name} Output Variable')


def add_output_variables(model: AccimModel) -> None:
    """Add the EMS output variables of ACCIS that the model does not have yet."""
    averaged = dict(_AVERAGED_OUTPUT_VARIABLES)
    if model.is_mixed_mode:
        averaged.update(_AVERAGED_OUTPUT_VARIABLES_MIXED_MODE)
    for name, (variable, units) in averaged.items():
        _add_output_variable(model, name, variable, 'Averaged', units)
    for name, (variable, units, data_type) in ZONE_OUTPUT_VARIABLES.items():
        for zone in model.ems_names:
            _add_output_variable(model, f'{name}_{zone}', f'{variable}_{zone}', data_type, units)
    if model.is_mixed_mode:
        for zone in model.ems_names:
            _add_output_variable(model, f'Ventilation Hours_{zone}', f'VentHours_{zone}', 'Summed', 'H')
    setpoints = dict(ZONE_SETPOINT_OUTPUT_VARIABLES)
    if model.is_mixed_mode:
        setpoints.update(_ZONE_SETPOINT_OUTPUT_VARIABLES_MIXED_MODE)
    for name, (variable, units) in setpoints.items():
        for zone in model.ems_names:
            _add_output_variable(model, f'{name}_{zone}', f'{variable}_{zone}', 'Averaged', units)


def _declared_global_variables(idf) -> set:
    """The names (in capitals) of the EMS global variables that the model declares."""
    return {str(name).strip().upper() for obj in idf.idfobjects['EnergyManagementSystem:GlobalVariable']
            for name in obj.fieldvalues[1:] if str(name).strip()}


def _new_global_variables(model: AccimModel, names, declared: set) -> None:
    """Declare the EMS global variables that are not declared yet, in one object."""
    names = [name for name in names if name.upper() not in declared]
    if not names:
        return
    declared.update(name.upper() for name in names)
    fields = {f'Erl_Variable_{n}_Name': name for n, name in enumerate(names, start=1)}
    model.idf.newidfobject('EnergyManagementSystem:GlobalVariable', **fields)


def add_global_variables(model: AccimModel) -> None:
    """Add the EMS global variables of ACCIS that the model does not declare yet.

    Those of the model stay, since its own EMS programs (or EMS output variables) may use them."""
    declared = _declared_global_variables(model.idf)
    _new_global_variables(model, _GLOBAL_VARIABLES, declared)
    for zone in model.ems_names:
        _new_global_variables(model, [f'{name}_{zone}' for name in _ZONE_GLOBAL_VARIABLES], declared)
    if model.is_mixed_mode:
        _new_global_variables(model, _GLOBAL_VARIABLES_MIXED_MODE, declared)
        for zone in model.ems_names:
            _new_global_variables(model, [f'{name}_{zone}' for name in _ZONE_GLOBAL_VARIABLES_MIXED_MODE], declared)
        for window in model.windows:
            _new_global_variables(model, [f'{window}_MyVOF'], declared)
    # The static setpoints of JPN Aqilah 2025 (and of INT Sun2026 SET), if the model has its EMS code
    # (accim.sim.ems.static_setpoints)
    set_static_setpoint_variables(model.idf)
    model.log('Global variables objects have been added')


def add_internal_variables(model: AccimModel) -> None:
    """Add the EMS internal variables of the floor area and volume of each zone (ZFA_<zone>, ZAV_<zone>) that the
    model does not have yet.

    Those of the model stay, since its own EMS programs may use them."""
    for name, zone in zip(model.ems_names, model.ems_zones):
        for prefix, data_type in (('ZFA_', 'Zone Floor Area'), ('ZAV_', 'Zone Air Volume')):
            if model.idf.getobject('EnergyManagementSystem:InternalVariable', prefix + name) is not None:
                model.log(f'Not added - {prefix + name} Internal Variable')
                continue
            model.idf.newidfobject('EnergyManagementSystem:InternalVariable', Name=prefix + name,
                                   Internal_Data_Index_Key_Name=zone, Internal_Data_Type=data_type)
    model.log('Internal variables objects have been added')


def add_sensor(model: AccimModel, name: str, key: str, variable: str) -> None:
    """Add an EMS sensor of an output variable unless the model has one with that name."""
    if model.idf.getobject('EnergyManagementSystem:Sensor', name) is not None:
        model.log(f'Not added - {name} Sensor')
        return
    model.idf.newidfobject('EnergyManagementSystem:Sensor', Name=name,
                           OutputVariable_or_OutputMeter_Index_Key_Name=key,
                           OutputVariable_or_OutputMeter_Name=variable)
    model.log(f'Added - {name} Sensor')


def add_sensors(model: AccimModel) -> None:
    """Add the EMS sensors of ACCIS that the model does not have yet."""
    # The running mean outdoor temperatures of the comfort models of the occupants of the first target
    key = model.ems_keys[0]
    add_sensor(model, 'RMOT', key,
               'Zone Thermal Comfort CEN 15251 Adaptive Model Running Average Outdoor Air Temperature')
    add_sensor(model, 'PMOT', key,
               'Zone Thermal Comfort ASHRAE 55 Adaptive Model Running Average Outdoor Air Temperature')
    for name, occupancy_key, variable in zip(model.ems_names, model.occupancy_keys, model.occupancy_variables):
        add_sensor(model, f'Occ_count_{name}', occupancy_key, variable)
    for name, zone in zip(model.ems_names, model.ems_zones):
        add_sensor(model, f'{name}_OpT', zone, 'Zone Operative Temperature')
        if model.is_mixed_mode:
            add_sensor(model, f'{name}_WindSpeed', zone, 'Zone Outdoor Air Wind Speed')
            add_sensor(model, f'{name}_OutT', zone, 'Zone Outdoor Air Drybulb Temperature')
    if model.is_mixed_mode:
        for window, zone in zip(model.windows, model.window_zones):
            add_sensor(model, f'{window}_OpT', zone, 'Zone Operative Temperature')
            add_sensor(model, f'{window}_WindSpeed', zone, 'Zone Outdoor Air Wind Speed')
            add_sensor(model, f'{window}_OutT', zone, 'Zone Outdoor Air Drybulb Temperature')
            # The occupancy of the target of the zone of the window
            occupancy_key, variable = f'People {zone}', 'People Occupant Count'
            for target_zone, target_key, target_variable in zip(model.ems_zones, model.occupancy_keys,
                                                                 model.occupancy_variables):
                if target_zone.lower() == zone.lower():
                    occupancy_key, variable = target_key, target_variable
                    break
            add_sensor(model, f'{window}_Occ_count', occupancy_key, variable)
    add_sensor(model, 'OutT', 'Environment', 'Site Outdoor Air Drybulb Temperature')


def add_design_day_sensor(model: AccimModel) -> None:
    """Add the EMS sensor DesignDay, the value of the schedule of the design days (1 on the days of the types
    SummerDesignDay and WinterDesignDay, see :data:`accim.sim.hvac.schedules.DESIGN_DAY_SCHEDULE`), which the programs
    ApplyAST_<zone> and SetWindowOperation_<window> of mixed mode read (ScriptTypes 'vrf_mm' and 'ex_mm'), and the
    program CloseWindowsOnDesignDays of full air-conditioning (:mod:`accim.sim.ems.design_days`): on the design days,
    the zones are air-conditioned with the windows closed, so that EnergyPlus sizes the HVAC systems for the setpoints,
    also on the design days without occupants."""
    add_design_day_schedule(model)
    add_sensor(model, 'DesignDay', DESIGN_DAY_SCHEDULE, 'Schedule Value')


def _add_actuator(model: AccimModel, name: str, component: str, component_type: str, control_type: str) -> None:
    """Add an EMS actuator unless the model has one with that name."""
    if model.idf.getobject('EnergyManagementSystem:Actuator', name) is not None:
        model.log(f'Not added - {name} Actuator')
        return
    model.idf.newidfobject('EnergyManagementSystem:Actuator', Name=name, Actuated_Component_Unique_Name=component,
                           Actuated_Component_Type=component_type, Actuated_Component_Control_Type=control_type)
    model.log(f'Added - {name} Actuator')


def _add_schedule_actuator(model: AccimModel, name: str, schedule: str) -> None:
    """Add an EMS actuator of the value of a schedule, with the type that the schedule has: a model can have those of
    accim as schedules of another type."""
    object_type, _ = find_schedule(model.idf, schedule)
    _add_actuator(model, name, schedule, object_type or 'Schedule:Compact', 'Schedule Value')


def add_actuators(model: AccimModel) -> None:
    """Add the EMS actuators of the setpoint schedules of each zone and, in mixed mode, of the windows."""
    for name in model.ems_names:
        for setpoint in ('AHST', 'ACST'):
            _add_schedule_actuator(model, f'{setpoint}_Act_{name}', f'{setpoint}_Sch_{name}')
    if model.is_mixed_mode:
        for window, window_orig in zip(model.windows, model.windows_orig):
            if model.natural_ventilation_type == 'Scheduled':
                _add_schedule_actuator(model, f'{window}_VentOpenFact', model.scheduled_ventilation[window_orig])
            else:
                _add_actuator(model, f'{window}_VentOpenFact', window_orig, 'AirFlow Network Window/Door Opening',
                              'Venting Opening Factor')


def _add_average(model: AccimModel, global_variables, key: str, terms, output_name: str, data_type: str,
                 units: str) -> None:
    idf = model.idf
    variable = f'{key}BuildAvg'
    if variable in global_variables:
        model.log(f'Not added - Make{variable} GlobalVariable')
    else:
        idf.newidfobject('EnergyManagementSystem:GlobalVariable', Erl_Variable_1_Name=variable)
        model.log(f'Added - {variable} GlobalVariable')
    program = f'Make{variable}'
    if idf.getobject('EnergyManagementSystem:ProgramCallingManager', program) is not None:
        model.log(f'Not added - {program} ProgramCallingManager')
    else:
        idf.newidfobject('EnergyManagementSystem:ProgramCallingManager', Name=program,
                         EnergyPlus_Model_Calling_Point='BeginTimestepBeforePredictor', Program_Name_1=program)
        model.log(f'Added - {program} ProgramCallingManager')
    if idf.getobject('EnergyManagementSystem:Program', program) is not None:
        model.log(f'Not added - {program} Program')
    else:
        add_program(idf, program, [f'set {variable}Num = ' + '+'.join(terms), f'set {variable}Den = {len(terms)}',
                                   f'set {variable} = {variable}Num/{variable}Den'])
        model.log(f'Added - {program} Program')
    if output_name is None:
        return
    if idf.getobject('EnergyManagementSystem:OutputVariable', output_name) is not None:
        model.log(f'Not added - {output_name} EMS OutputVariable')
    else:
        idf.newidfobject('EnergyManagementSystem:OutputVariable', Name=output_name, EMS_Variable_Name=variable,
                         Type_of_Data_in_Variable=data_type, Update_Frequency='ZoneTimestep', Units=units)
        model.log(f'Added - {output_name} EMS OutputVariable')


def add_building_averages(model: AccimModel) -> None:
    """Add the building averages of the hours of each zone and of some outputs (argument add_building_averages)."""
    idf = model.idf
    names = [name for obj in idf.idfobjects['EnergyManagementSystem:GlobalVariable'] for name in obj.fieldvalues[1:]]
    for key in _HOURS_TO_AVERAGE:
        terms = [name for name in names if name.split('_')[0].lower() == key.lower()]
        if not terms:
            # No zone has the variable (the ventilation hours of full air-conditioning)
            continue
        outputs = [o for o, (variable, _, _) in ZONE_OUTPUT_VARIABLES.items() if variable.lower() == key.lower()]
        _add_average(model, names, key, terms, None, '', '')
        for output in outputs:
            _add_average_output(model, output, key)
    for output, (suffix, key, units, data_type) in _OUTPUTS_TO_AVERAGE.items():
        if output.startswith('AFN') and not idf.idfobjects['AirflowNetwork:SimulationControl']:
            # EnergyPlus stops if a sensor reads an output variable that the model does not have
            model.log(f'Not added - building average of {output} (the model has no AirflowNetwork)')
            continue
        # One sensor per zone: that of the zone if the model has it (the names of EMS objects are
        # case-insensitive), or a new one
        sensors = list(idf.idfobjects['EnergyManagementSystem:Sensor'])
        all_names = {str(s.Name).upper() for s in sensors} | {str(name).upper() for name in names} | taken_names(idf)
        zone_sensors = {}
        for sensor in sensors:
            if sensor.OutputVariable_or_OutputMeter_Name.lower() == output.lower():
                zone_sensors.setdefault(sensor.OutputVariable_or_OutputMeter_Index_Key_Name.upper(), sensor.Name)
        terms = []
        for zone, zone_orig in zip(model.zones, model.zones_orig):
            sensor = zone_sensors.get(zone_orig.upper())
            if sensor is not None:
                model.log(f'Not added - {sensor} Sensor')
            else:
                # The zones without occupants, whose names nothing has checked: a valid name, and another number if an
                # EMS variable has it ('SPACE5-1' and 'SPACE5_1', for instance)
                base = sanitize_ems_name(zone)
                base = f'{base if begins_as_ems_name(base) else "Z" + base}_{suffix}'
                sensor, number = base, 1
                while sensor.upper() in all_names:
                    number += 1
                    sensor = f'{base}_{number}'
                idf.newidfobject('EnergyManagementSystem:Sensor', Name=sensor,
                                 OutputVariable_or_OutputMeter_Index_Key_Name=zone_orig,
                                 OutputVariable_or_OutputMeter_Name=output)
                all_names.add(sensor.upper())
                model.log(f'Added - {sensor} Sensor')
            terms.append(sensor)
        _add_average(model, names, key, terms, f'{output}_Building_Average', data_type, units)


def _add_average_output(model: AccimModel, output: str, key: str) -> None:
    name = f'{output}_Building_Average'
    if model.idf.getobject('EnergyManagementSystem:OutputVariable', name) is not None:
        model.log(f'Not added - {name} EMS OutputVariable')
        return
    model.idf.newidfobject('EnergyManagementSystem:OutputVariable', Name=name, EMS_Variable_Name=f'{key}BuildAvg',
                           Type_of_Data_in_Variable='Summed', Update_Frequency='ZoneTimestep', Units='H')
    model.log(f'Added - {name} EMS OutputVariable')


def remove_ems_objects(idf, programs: Iterable[str] = (), variables: Iterable[str] = (),
                       outputs: Iterable[str] = ()) -> bool:
    """Remove from a model some EMS objects that accim added to it, by name (whatever its case).

    :param programs: EMS programs, with the program calling managers of the same name and the lines that run them in
        the programs RunACCIS_<zone>.
    :param variables: EMS global variables (an object with other variables keeps those).
    :param outputs: EMS output variables, with the Output:Variable objects that request them.
    :return: True if the model had one of them.
    """
    from accim.sim.ems.inputs import RUN_PROGRAM_PREFIX
    from accim.sim.ems.programs import set_program_lines

    changed = False
    names = {str(name).strip().upper() for name in programs}
    if names:
        for object_type in ('EnergyManagementSystem:Program', 'EnergyManagementSystem:ProgramCallingManager'):
            for obj in [o for o in idf.idfobjects[object_type] if str(o.Name).strip().upper() in names]:
                idf.removeidfobject(obj)
                changed = True
        run_lines = {f'RUN {name}' for name in names}
        for program in idf.idfobjects['EnergyManagementSystem:Program']:
            if str(program.Name).strip().upper().startswith(RUN_PROGRAM_PREFIX.upper()):
                lines = [str(value).strip() for value in program.fieldvalues[2:]]
                kept = [line for line in lines if ' '.join(line.upper().split()) not in run_lines]
                if kept != lines:
                    set_program_lines(program, kept)
                    changed = True
    names = {str(name).strip().upper() for name in variables}
    if names:
        for obj in list(idf.idfobjects['EnergyManagementSystem:GlobalVariable']):
            declared = [str(value).strip() for value in obj.fieldvalues[1:] if str(value).strip()]
            kept = [name for name in declared if name.upper() not in names]
            if kept == declared:
                continue
            changed = True
            if kept:
                del obj.fieldvalues[1:]
                for number, name in enumerate(kept, start=1):
                    obj[f'Erl_Variable_{number}_Name'] = name
            else:
                idf.removeidfobject(obj)
    names = {str(name).strip().upper() for name in outputs}
    if names:
        for object_type, field in (('EnergyManagementSystem:OutputVariable', 'Name'),
                                   ('Output:Variable', 'Variable_Name')):
            for obj in [o for o in idf.idfobjects[object_type] if str(getattr(o, field)).strip().upper() in names]:
                idf.removeidfobject(obj)
                changed = True
    return changed


def remove_building_averages(idf) -> bool:
    """Take away from a model the building averages of :func:`add_building_averages`: their programs
    ``Make<name>BuildAvg`` with their calling managers, their EMS global variables and their outputs (with the
    Output:Variable objects that request them). The sensors that they read stay, which other programs may read.

    :return: True if the model had them.
    """
    matches = [re.fullmatch(r'Make(\w+BuildAvg)', str(program.Name).strip(), re.IGNORECASE)
               for program in idf.idfobjects['EnergyManagementSystem:Program']]
    variables = [match.group(1) for match in matches if match]
    reported = {variable.upper() for variable in variables}
    outputs = [str(output.Name) for output in idf.idfobjects['EnergyManagementSystem:OutputVariable']
               if str(output.EMS_Variable_Name).strip().upper() in reported]
    return bool(variables) and remove_ems_objects(idf, [f'Make{variable}' for variable in variables], variables,
                                                  outputs)
