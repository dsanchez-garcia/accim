# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""Outputs of the models (Output:Variable and Output:Meter objects) and output control objects."""

import os
import re
import warnings
from typing import Iterable, Optional

import pandas as pd

from accim._stack_level import find_stack_level
from accim.sim.model import AccimModel

__all__ = [
    'HVAC_READING_OUTPUTS',
    'HVAC_READING_OUTPUTS_EXISTING_HVAC',
    'HVAC_READING_PROGRAM',
    'OUTPUT_DATAFRAME_COLUMNS',
    'add_detailed_outputs',
    'add_ems_debug_output',
    'add_output_control_files',
    'add_simplified_outputs',
    'add_standard_outputs',
    'add_variable_dictionary',
    'enable_sizing_calculations',
    'hvac_reading_variable',
    'output_variables_dataframe',
    'remove_duplicated_outputs',
    'remove_existing_outputs',
    'remove_hvac_reading_outputs',
    'select_custom_outputs',
    'take_output_dataframe',
]

OUTPUT_DATAFRAME_COLUMNS = ['key_value', 'variable_name', 'reporting_frequency', 'schedule_name']

_STANDARD_OUTPUTS = (
    'Zone Thermostat Operative Temperature',
    'Zone Thermostat Air Temperature',
    'Zone Operative Temperature',
    'Zone Thermal Comfort CEN 15251 Adaptive Model Running Average Outdoor Air Temperature',
    'Zone Thermal Comfort ASHRAE 55 Adaptive Model Running Average Outdoor Air Temperature',
    'Cooling Coil Total Cooling Rate',
    'Heating Coil Heating Rate',
    'Facility Total HVAC Electric Demand Power',
    'Facility Total HVAC Electricity Demand Rate',
    'AFN Surface Venting Window or Door Opening Factor',
    'AFN Zone Infiltration Air Change Rate',
    'AFN Zone Infiltration Volume',
    'AFN Zone Ventilation Air Change Rate',
    'AFN Zone Ventilation Volume',
    'Zone Ventilation Standard Density Air Change Rate',
)
_PMV_OUTPUTS = ('Zone Thermal Comfort Fanger Model PMV', 'Zone Thermal Comfort Fanger Model PPD')
_SIMPLIFIED_OUTPUTS = ('Zone Operative Temperature', 'Cooling Coil Total Cooling Rate', 'Heating Coil Heating Rate')
_DETAILED_OUTPUTS = ('AFN Surface Venting Window or Door Opening Factor',
                     'Zone Ventilation Standard Density Air Change Rate')
_SITE_OUTPUTS = ('Site Outdoor Air Drybulb Temperature', 'Site Wind Speed', 'Site Outdoor Air Relative Humidity')
#: The outputs of the zones of the windows and doors that their EMS programs of mixed mode read (the sensors
#: <window>_OutT and <window>_WindSpeed) and the standard outputs lack; output type 'detailed' adds them
_WINDOW_PROGRAM_OUTPUTS = ('Zone Outdoor Air Drybulb Temperature', 'Zone Outdoor Air Wind Speed')
#: What the EMS programs of mixed mode read of the HVAC system of each zone at the beginning of each timestep: the
#: values of their sensors (``<zone>_CoolCoil`` and ``<zone>_HeatCoil`` with the VRF systems of accim,
#: ``<zone>_LoadToSetpoint`` with the existing HVAC systems), which are those of the last system timestep of the
#: previous timestep and not its means, which is what the outputs of the coils at timestep frequency are. Output type
#: 'detailed' adds them as outputs of the EMS (``<name>_<zone>``, W), name -> suffix of the sensor: with them, check 2
#: of verify_accim_simulation knows whether the EMS read the HVAC system of a zone as off.
HVAC_READING_OUTPUTS = {'Cooling Coil Rate Read by the EMS': 'CoolCoil',
                        'Heating Coil Rate Read by the EMS': 'HeatCoil'}
HVAC_READING_OUTPUTS_EXISTING_HVAC = {'Load to Setpoint Read by the EMS': 'LoadToSetpoint'}
#: The program that copies those sensors into EMS global variables (``<suffix>Read_<zone>``) when the programs of
#: the ACCIS run, at the beginning of each timestep, and the outputs report the copies. Not the sensors themselves:
#: EnergyPlus reads the sensors again at every calling point at which an EMS program runs, so in a model with a
#: program of its own later in the timestep an output of a sensor has what the coil does in the timestep itself
#: (measured on 2026-12-23 with EnergyPlus 25.1, by the second review of that day: 63 of 432 timesteps with another
#: value, and none with the ACCIS alone).
HVAC_READING_PROGRAM = 'ReadHVACSensors'
_VRF_OUTPUTS = ('VRF Heat Pump Cooling Electricity Energy', 'VRF Heat Pump Heating Electricity Energy')
#: The outputs of the backup ideal loads air systems (``existing_hvac_ideal_loads_backup``): the loads to the
#: setpoints that the existing HVAC systems do not meet.
_IDEAL_LOADS_BACKUP_OUTPUTS = ('Zone Ideal Loads Zone Sensible Heating Rate',
                               'Zone Ideal Loads Zone Sensible Cooling Rate')
_METERS = ('EnergyTransfer:HVAC', 'Electricity:HVAC', 'DistrictHeating:Facility', 'DistrictCooling:Facility',
           'Heating:EnergyTransfer', 'Cooling:EnergyTransfer', 'Heating:Electricity', 'Cooling:Electricity')
_SIZING_PERIODS = ('SizingPeriod:DesignDay', 'SizingPeriod:WeatherFileDays', 'SizingPeriod:WeatherFileConditionType')


def _new_output(model: AccimModel, key: str, variable: str, frequency: str) -> None:
    model.idf.newidfobject('Output:Variable', Key_Value=key, Variable_Name=variable,
                           Reporting_Frequency=frequency, Schedule_Name='')
    model.log(f'Added - {key} {variable} Reporting Frequency {frequency} Output:Variable data')


def _variables_of_frequency(model: AccimModel, frequency: str) -> list:
    return [o.Variable_Name for o in model.idf.idfobjects['Output:Variable'] if o.Reporting_Frequency == frequency]


def _add_scheduled_ventilation_outputs(model: AccimModel, frequency: str) -> None:
    """The values of the schedules that open the ventilation objects of the zones (scheduled natural ventilation)."""
    if model.natural_ventilation_type != 'Scheduled':
        return
    for schedule in model.scheduled_ventilation.values():
        exists = any(o.Variable_Name == 'Schedule Value' and o.Key_Value == schedule
                     for o in model.idf.idfobjects['Output:Variable'] if o.Reporting_Frequency == frequency)
        if not exists:
            _new_output(model, schedule, 'Schedule Value', frequency)


def _add_ideal_loads_backup_outputs(model: AccimModel, frequency: str) -> None:
    """The heating and cooling of the backup ideal loads air systems of the existing HVAC systems."""
    for backup in getattr(model, 'ideal_loads_backups', ()):
        for variable in _IDEAL_LOADS_BACKUP_OUTPUTS:
            _new_output(model, backup, variable, frequency)


def remove_existing_outputs(model: AccimModel) -> None:
    """Remove the Output:Variable, Output:Meter and Output:EnvironmentalImpactFactors objects."""
    for object_type in ('Output:EnvironmentalImpactFactors', 'Output:Meter', 'Output:Variable'):
        model.idf.removeallidfobjects(object_type)


def add_simplified_outputs(model: AccimModel, frequencies: Iterable[str]) -> None:
    """Add the operative temperature and the coil rates (and PMV and PPD with 'pmv' control, and the heating and
    cooling of the backup ideal loads air systems)."""
    outputs = _SIMPLIFIED_OUTPUTS + (_PMV_OUTPUTS if model.setpoint_type == 'pmv' else ())
    for frequency in frequencies:
        for variable in outputs:
            _new_output(model, '*', variable, frequency.capitalize())
        _add_ideal_loads_backup_outputs(model, frequency.capitalize())


def only_at_timestep(output: str) -> bool:
    """True if an output of the EMS of a zone is one of those that say what the windows do in each timestep (with
    ``mixed_mode_control='rule'`` and with ventilation control 4, in the ACCIS and with the setpoints based on the
    PMV). accim requests them at timestep frequency only, since their averages say nothing, so what requests all the
    outputs of the EMS of a model, which may have them already, leaves them out at the other frequencies."""
    from accim.sim.ems.mixed_mode_control import TIMESTEP_OUTPUTS
    from accim.sim.pmv_mixed_mode import TIMESTEP_OUTPUTS as PMV_TIMESTEP_OUTPUTS

    return output.upper().startswith(tuple(f'{name}_'.upper() for name in (*TIMESTEP_OUTPUTS, *PMV_TIMESTEP_OUTPUTS)))


def add_standard_outputs(model: AccimModel, frequencies: Iterable[str]) -> None:
    """Add the EMS output variables of ACCIS and the main outputs of the zones, HVAC systems, site and meters."""
    idf = model.idf
    ems_outputs = [v.Name for v in idf.idfobjects['EnergyManagementSystem:OutputVariable']]
    outputs = _STANDARD_OUTPUTS + (_PMV_OUTPUTS if model.setpoint_type == 'pmv' else ())
    for frequency in frequencies:
        frequency = frequency.capitalize()
        existing = _variables_of_frequency(model, frequency)
        for variable in ems_outputs:
            if variable in existing or variable.startswith('WIP') \
                    or variable.startswith('Adaptive Thermal Comfort Cost Index') \
                    or (frequency != 'Timestep' and only_at_timestep(variable)):
                continue
            _new_output(model, '*', variable, frequency)
        for variable in outputs:
            if variable not in existing:
                _new_output(model, '*', variable, frequency)
        for output in [o for o in idf.idfobjects['Output:Variable'] if o.Reporting_Frequency == frequency]:
            if any(variable in output.Variable_Name for variable in outputs):
                output.Schedule_Name = ''
        for variable in _SITE_OUTPUTS:
            if variable not in existing:
                _new_output(model, 'Environment', variable, frequency)
        for zone in model.ems_names:
            _new_output(model, f'AHST_Sch_{zone}', 'Schedule Value', frequency)
            _new_output(model, f'ACST_Sch_{zone}', 'Schedule Value', frequency)
        _add_scheduled_ventilation_outputs(model, frequency)
        _add_ideal_loads_backup_outputs(model, frequency)
        if model.script_type.startswith('vrf'):
            for variable in _VRF_OUTPUTS:
                _new_output(model, '*', variable, frequency)
            for zone in model.zones:
                _new_output(model, f'{zone} VRF Indoor Unit DX Cooling Coil', 'Cooling Coil Total Cooling Rate',
                            frequency)
                _new_output(model, f'{zone} VRF Indoor Unit DX Heating Coil', 'Heating Coil Heating Rate', frequency)
    for frequency in frequencies:
        meters = [m.Key_Name for m in idf.idfobjects['Output:Meter'] if m.Reporting_Frequency.upper() == frequency.upper()]
        for meter in _METERS:
            if meter in meters:
                warnings.warn(f"Output:Meter '{meter}' ({frequency}) already exists. Skipping.",
                              stacklevel=find_stack_level())
                continue
            idf.newidfobject('Output:Meter', Key_Name=meter, Reporting_Frequency=frequency.capitalize())
            model.log(f'Added Output:Meter for {meter} ({frequency})')


def _add_window_program_outputs(model: AccimModel, frequency: str) -> None:
    """In mixed mode, the outputs of the zones of the windows and doors that their EMS programs read and the standard
    outputs lack: their outdoor air temperature and wind speed and, with the existing HVAC systems ('ex_mm'), the
    load to the setpoints that their thermostats ask for."""
    if not model.is_mixed_mode:
        return
    variables = _WINDOW_PROGRAM_OUTPUTS
    if model.script_type == 'ex_mm':
        from accim.sim.hvac.existing import LOAD_TO_SETPOINT_OUTPUT

        variables += (LOAD_TO_SETPOINT_OUTPUT,)
    existing = {(str(output.Key_Value).upper(), output.Variable_Name)
                for output in model.idf.idfobjects['Output:Variable'] if output.Reporting_Frequency == frequency}
    for zone in dict.fromkeys(model.window_zones):
        for variable in variables:
            if (zone.upper(), variable) not in existing and ('*', variable) not in existing:
                _new_output(model, zone, variable, frequency)


def hvac_reading_variable(zone: str, sensor: str) -> str:
    """The EMS global variable with the copy of a sensor of the HVAC system of a zone (``CoolCoilRead_<zone>``...),
    which the program :data:`HVAC_READING_PROGRAM` sets."""
    return f'{sensor}Read_{zone}'


def remove_hvac_reading_outputs(idf) -> bool:
    """Take away from a model what the output type 'detailed' adds to report what the EMS programs read of the HVAC
    system of each zone: the program :data:`HVAC_READING_PROGRAM` with its calling manager, its global variables and
    its outputs (with the Output:Variable objects that request them). A program of that name with lines that accim does
    not write stays, with them.

    :return: True if the model had it.
    """
    from accim.sim.ems.objects import remove_ems_objects

    program = idf.getobject('EnergyManagementSystem:Program', HVAC_READING_PROGRAM)
    if program is None:
        return False
    sensors = '|'.join({**HVAC_READING_OUTPUTS, **HVAC_READING_OUTPUTS_EXISTING_HVAC}.values())
    lines = [str(line).strip() for line in program.fieldvalues[2:] if str(line).strip()]
    matches = [re.fullmatch(rf'set\s+((?:{sensors})Read_\w+)\s*=\s*\w+_(?:{sensors})', line, re.IGNORECASE)
               for line in lines]
    if not all(matches):
        return False
    variables = [match.group(1) for match in matches if match]
    reported = {variable.upper() for variable in variables}
    outputs = [str(output.Name) for output in idf.idfobjects['EnergyManagementSystem:OutputVariable']
               if str(output.EMS_Variable_Name).strip().upper() in reported]
    return remove_ems_objects(idf, [HVAC_READING_PROGRAM], variables, outputs)


def _add_hvac_reading_outputs(model: AccimModel, frequency: str) -> None:
    """In mixed mode, what the EMS programs read of the HVAC system of each zone (:data:`HVAC_READING_OUTPUTS`, or
    :data:`HVAC_READING_OUTPUTS_EXISTING_HVAC` with 'ex_mm'): the program :data:`HVAC_READING_PROGRAM`, which copies
    the sensors at the beginning of each timestep, with its program calling manager and its global variables; an
    output of the EMS of each copy; and its Output:Variable object.

    Each of them is added if the model lacks it, so that a model with a part of them (objects of its own with these
    names, or outputs of these names that report something else) ends with all of them: a program of that name gets
    the lines that it lacks, and an output of the EMS of one of those names reports the copy. If the model runs that
    program at another calling point too, the copies are not those of the beginning of the timestep: a warning."""
    if not model.is_mixed_mode:
        return
    from accim.sim.ems.objects import _declared_global_variables, _new_global_variables
    from accim.sim.ems.programs import add_program, set_program_lines

    idf = model.idf
    readings = HVAC_READING_OUTPUTS_EXISTING_HVAC if model.script_type == 'ex_mm' else HVAC_READING_OUTPUTS
    lines = [f'set {hvac_reading_variable(zone, sensor)} = {zone}_{sensor}'
             for zone in model.ems_names for sensor in readings.values()]
    program = idf.getobject('EnergyManagementSystem:Program', HVAC_READING_PROGRAM)
    if program is None:
        add_program(idf, HVAC_READING_PROGRAM, lines)
        model.log(f'Added - {HVAC_READING_PROGRAM} Program')
    else:
        present = [' '.join(str(line).split()) for line in program.fieldvalues[2:] if str(line).strip()]
        missing = [line for line in lines if line.upper() not in {line.upper() for line in present}]
        if missing:
            set_program_lines(program, present + missing)
    point = 'BeginTimestepBeforePredictor'
    managers = idf.idfobjects['EnergyManagementSystem:ProgramCallingManager']
    points = {str(manager.EnergyPlus_Model_Calling_Point).strip().upper() for manager in managers
              if HVAC_READING_PROGRAM.upper() in {str(value).strip().upper() for value in manager.fieldvalues[3:]}}
    if point.upper() not in points:
        taken = {str(manager.Name).strip().upper() for manager in managers}
        name = next(name for name in (HVAC_READING_PROGRAM, *(f'{HVAC_READING_PROGRAM}_{n}' for n in range(2, 1000)))
                    if name.upper() not in taken)
        idf.newidfobject('EnergyManagementSystem:ProgramCallingManager', Name=name,
                         EnergyPlus_Model_Calling_Point=point, Program_Name_1=HVAC_READING_PROGRAM)
    if points - {point.upper()}:
        warnings.warn(f"The model runs the EMS program {HVAC_READING_PROGRAM} at another calling point too: the "
                      f"outputs '... Read by the EMS_<zone>' are then not what the EMS programs of accim read at the "
                      f"beginning of each timestep, and check 2 of verify_accim_simulation can report false "
                      f"mismatches. Give that program of the model another name.", UserWarning,
                      stacklevel=find_stack_level())
    declared = _declared_global_variables(idf)
    for zone in model.ems_names:
        _new_global_variables(model, [hvac_reading_variable(zone, sensor) for sensor in readings.values()], declared)
    existing = _variables_of_frequency(model, frequency)
    for zone in model.ems_names:
        for name, sensor in readings.items():
            output, copy = f'{name}_{zone}', hvac_reading_variable(zone, sensor)
            variable = idf.getobject('EnergyManagementSystem:OutputVariable', output)
            if variable is None:
                idf.newidfobject('EnergyManagementSystem:OutputVariable', Name=output, EMS_Variable_Name=copy,
                                 Type_of_Data_in_Variable='Averaged', Update_Frequency='ZoneTimestep',
                                 EMS_Program_or_Subroutine_Name='', Units='W')
                model.log(f'Added - {output} Output Variable')
            elif str(variable.EMS_Variable_Name).strip().upper() != copy.upper():
                # (as one of the sensor itself, which is not what the programs read in every model)
                variable.EMS_Variable_Name = copy
            if output not in existing:
                _new_output(model, '*', output, frequency)


def add_detailed_outputs(model: AccimModel, frequencies: Iterable[str]) -> None:
    """Add the opening factors of the windows and the ventilation air changes (after the standard outputs) and, in
    mixed mode, the outputs that the EMS programs of the windows read and the standard outputs lack
    (:data:`_WINDOW_PROGRAM_OUTPUTS`, the load to the setpoints with the existing HVAC systems, and what the EMS
    reads of the HVAC system of each zone, :data:`HVAC_READING_OUTPUTS`): with them, check 2 of
    :func:`accim.utils.verify_accim_simulation` is exact."""
    for frequency in frequencies:
        frequency = frequency.capitalize()
        existing = _variables_of_frequency(model, frequency)
        for variable in _DETAILED_OUTPUTS:
            if variable not in existing:
                _new_output(model, '*', variable, frequency)
        _add_scheduled_ventilation_outputs(model, frequency)
        _add_window_program_outputs(model, frequency)
        _add_hvac_reading_outputs(model, frequency)


def select_custom_outputs(model: AccimModel, input_function=None) -> None:
    """Ask which outputs to remove or keep, for each reporting frequency (output type 'custom').

    :param input_function: The function that asks each question and returns the answer (by default, ``input``).
    """
    input_function = input_function or input
    to_delete = []
    for frequency in ['Timestep', 'Hourly', 'Daily', 'Monthly', 'Runperiod']:
        outputs = [o for o in model.idf.idfobjects['Output:Variable'] if o.Reporting_Frequency == frequency]
        if not outputs:
            continue
        print(f'\nThe current existing outputs for {frequency} Frequency are:')
        print(*dict.fromkeys(o.Variable_Name for o in outputs), sep='\n')
        remove_or_keep = input_function(
            'Do you want to remove some input or keep it and remove all others? Please enter remove or keep:')
        names = input_function('Please enter these outputs (which must be contained in the list above) '
                               'separated by semicolon (;): ').split(';')
        if remove_or_keep.lower() == 'remove':
            to_delete += [o for o in outputs if o.Variable_Name in names]
        elif remove_or_keep.lower() == 'keep':
            to_delete += [o for o in outputs if o.Variable_Name not in names]
    for output in to_delete:
        model.idf.removeidfobject(output)


def remove_duplicated_outputs(model: AccimModel) -> None:
    """Remove the Output:Variable objects that repeat an earlier one (same key, variable, frequency and schedule)."""
    seen = set()
    for output in list(model.idf.idfobjects['Output:Variable']):
        identity = tuple(str(value).lower() for value in (output.Key_Value, output.Variable_Name,
                                                          output.Reporting_Frequency, output.Schedule_Name))
        if identity in seen:
            model.idf.removeidfobject(output)
        else:
            seen.add(identity)


def output_variables_dataframe(idf, file: Optional[str] = None) -> pd.DataFrame:
    """A DataFrame with the Output:Variable objects of a model (and the name of its file, if given)."""
    rows = [{'key_value': o.Key_Value, 'variable_name': o.Variable_Name,
             'reporting_frequency': o.Reporting_Frequency, 'schedule_name': o.Schedule_Name}
            for o in idf.idfobjects['Output:Variable']]
    df = pd.DataFrame(rows, columns=OUTPUT_DATAFRAME_COLUMNS, dtype=object)
    if file is not None:
        df.insert(0, 'file', file)
    return df


def take_output_dataframe(model: AccimModel, df_outputs: pd.DataFrame, file: Optional[str] = None) -> None:
    """Replace the Output:Variable objects with the rows of a DataFrame like the one of
    :func:`output_variables_dataframe` (only the rows of the file, if given)."""
    if 'reporting_frequency' not in df_outputs.columns and 'frequency' in df_outputs.columns:
        df_outputs = df_outputs.rename(columns={'frequency': 'reporting_frequency'})
    if file is not None:
        df_outputs = df_outputs[df_outputs['file'].str.contains(file, regex=False)]
    model.idf.removeallidfobjects('Output:Variable')
    for row in df_outputs.itertuples(index=False):
        model.idf.newidfobject('Output:Variable', Key_Value=row.key_value, Variable_Name=row.variable_name,
                               Reporting_Frequency=row.reporting_frequency.capitalize(),
                               Schedule_Name=row.schedule_name)
        model.log(f'Added - {row.key_value} {row.variable_name} Output:Variable data')


def add_output_control_files(model: AccimModel) -> None:
    """Make EnergyPlus write the CSV, MTR and ESO files. EnergyPlus 9.1 to 9.3 have no OutputControl:Files object: they
    always write the ESO and MTR files, and ReadVarsESO the CSV files from them (until 2027-01-01, their models stopped
    here with a KeyError)."""
    controls = model.idf.idfobjects.get('OUTPUTCONTROL:FILES')
    if controls is None:
        model.log(f'Not added - OutputControl:Files object, which EnergyPlus {model.energyplus_version} does not have')
        return
    if not controls:
        model.idf.newidfobject('OutputControl:Files', Output_CSV='Yes', Output_MTR='Yes', Output_ESO='Yes')
        model.log('Added - OutputControl:Files object')
        return
    controls[0].Output_CSV = 'Yes'
    controls[0].Output_MTR = 'Yes'
    controls[0].Output_ESO = 'Yes'
    model.log('Not added - OutputControl:Files object - Output CSV, MTR and ESO fields set to Yes')


def add_variable_dictionary(model: AccimModel) -> None:
    """Make EnergyPlus write the RDD file (the available outputs)."""
    if list(model.idf.idfobjects['Output:VariableDictionary']):
        model.log('Not added - Output:VariableDictionary object')
        return
    model.idf.newidfobject('Output:VariableDictionary', Key_Field='IDF', Sort_Option='Unsorted')
    model.log('Added - Output:VariableDictionary object')


def add_ems_debug_output(model: AccimModel) -> None:
    """Make EnergyPlus write the EDD file with the EMS actuators, internal variables and errors (argument debug_ems)."""
    if list(model.idf.idfobjects['Output:EnergyManagementSystem']):
        model.log('Not added - Output:EnergyManagementSystem object')
        return
    model.idf.newidfobject('Output:EnergyManagementSystem', Actuator_Availability_Dictionary_Reporting='Verbose',
                           Internal_Variable_Availability_Dictionary_Reporting='Verbose',
                           EMS_Runtime_Language_Debug_Output_Level='Verbose')
    model.log('Added - Output:EnergyManagementSystem object')


def enable_sizing_calculations(model: AccimModel) -> None:
    """Enable the zone, system and plant sizing calculations (the VRF systems are autosized).

    EnergyPlus also needs sizing periods to size the systems: if the model has Sizing:Zone, Sizing:System or
    Sizing:Plant objects (the VRF systems of accim add Sizing:Zone objects) but no SizingPeriod objects, it stops
    ('Sizing for Zones has been requested but there are no design environments specified' and the like,
    ``CheckEnvironmentSpecifications``), so a warning tells how to add them.
    """
    idf = model.idf
    controls = list(idf.idfobjects['SimulationControl'])
    if not controls:
        idf.newidfobject('SimulationControl', Do_Zone_Sizing_Calculation='Yes',
                         Do_System_Sizing_Calculation='Yes', Do_Plant_Sizing_Calculation='Yes',
                         Run_Simulation_for_Sizing_Periods='Yes',
                         Run_Simulation_for_Weather_File_Run_Periods='Yes')
        model.log('Added - SimulationControl object with Sizing parameters enabled')
    else:
        control = controls[0]
        control.Do_Zone_Sizing_Calculation = 'Yes'
        control.Do_System_Sizing_Calculation = 'Yes'
        control.Do_Plant_Sizing_Calculation = 'Yes'
        model.log('Modified - SimulationControl object: enabled Zone, System, and Plant Sizing Calculations')
    sized = any(idf.idfobjects[kind] for kind in ('Sizing:Zone', 'Sizing:System', 'Sizing:Plant'))
    has_sizing_periods = any(idf.idfobjects[kind] for kind in _SIZING_PERIODS)
    if sized and not has_sizing_periods:
        warnings.warn(
            f'The model {_model_label(model)} has no sizing periods (SizingPeriod:DesignDay, '
            f'SizingPeriod:WeatherFileDays or SizingPeriod:WeatherFileConditionType objects), so EnergyPlus cannot '
            f'size its HVAC systems and will stop ("Sizing for ... has been requested but there are no design '
            f'environments specified"). Add the design days of its location (for instance, from the .ddy file of '
            f'the EPW) or SizingPeriod:WeatherFileDays objects.',
            stacklevel=find_stack_level(),
        )


def _model_label(model: AccimModel) -> str:
    """The name of the IDF file of a model (an IDF object read from text has none), or the name of the model."""
    idfname = getattr(model.idf, 'idfname', None)
    if isinstance(idfname, (str, os.PathLike)):
        return os.path.splitext(os.path.basename(os.fspath(idfname)))[0]
    return model.name
