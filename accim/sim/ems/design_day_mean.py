# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The mean outdoor temperature with which EnergyPlus sizes the HVAC systems.

The adaptive setpoints need a mean outdoor temperature of the previous days, and most comfort standards read one of the
two that EnergyPlus calculates (the sensors RMOT, of CEN 15251, and PMOT, of ASHRAE 55). EnergyPlus does not calculate
them in its zone sizing calculations, where both are 0: before accim 1.2.0, the systems were sized with the setpoints of
an outdoor mean of 0 °C, those of the coldest weather, so they were too big for the cooling (the decision of the author
of 2026-12-29, ``notes/decisions.md``: in a year of the sample model in Seville with ASHRAE 55, 17 % less cooling
capacity and 11 % less electricity with those of the design day).

The program ``SetDesignDayMean``, the first one of each timestep, gives both sensors the mean outdoor temperature of the
design day while EnergyPlus sizes the zones: that of its previous day, since EnergyPlus repeats each design day until
the building converges, or the temperature of its first timestep on the first of those days. All the running means of a
design day that is repeated are that mean. The programs of the outdoor metrics that the EMS calculates
(:mod:`accim.sim.ems.outdoor_metric`) take it too, and so do the setpoints of the ATHB
(:class:`accim.sim.comfort_hooks.AthbSetpointHook`).

Only the VRF systems of accim whose supply air temperature is that of a temperature difference
(``supply_air_temp_input_method='temperature difference'``) are sized so (:func:`sized_with_the_design_days`): their air
flow is the load of the zone divided by that difference. The air flow of a system that is sized with a supply air
temperature is the load divided by the difference between the setpoint and that temperature, and the adaptive cooling
setpoint of the design day is one of the highest of the year: with 30 °C instead of 24 °C, a supply air of 14 °C and a
load 14 % smaller, 44 % less air, which does not cool the zone to the setpoints of the milder days. So the VRF systems
with ``'supply air temperature'`` and the existing HVAC systems of the model (the script types ``ex_ac`` and ``ex_mm``)
keep the size of the versions before 1.2.0: the outdoor mean of all the comfort standards is 0 °C while EnergyPlus sizes
them, also of those whose outdoor metric the EMS calculates.

EnergyPlus sizes the zones before its first environment, so the program knows that it has finished by the variable
``SizingDone``, which ``InitASTvariables`` sets at the beginning of each environment: from then on the program does
nothing, and RMOT and PMOT are those of EnergyPlus. A variable without a value makes any condition false (which is an
error out of the sizing), and hence the lines ``if SizingDone == 1`` and ``else``.

The programs know the first timestep of a day by its hour and its minute (:data:`FIRST_TIMESTEP`): the number of the
timestep, ``TimeStepNum``, is not a variable of the EMS of EnergyPlus 9.1 to 9.3, where a condition with it is never
true in the sizing and stops the simulation afterwards.
"""

from typing import List

from accim.sim.ems.programs import add_program, get_program_lines, set_program_lines

__all__ = ['FIRST_TIMESTEP', 'INIT_LINE', 'PROGRAM', 'SIZING_DONE', 'VARIABLE', 'VARIABLES', 'add_design_day_mean',
           'program_lines', 'sized_with_the_design_days']

#: The program, and its program calling manager
PROGRAM = 'SetDesignDayMean'
#: The EMS variable with the mean outdoor temperature of the design day
VARIABLE = 'DesignDayMean'
#: The EMS variable that has a value, 1, once EnergyPlus has sized the zones
SIZING_DONE = 'SizingDone'
#: The EMS global variables of the program
VARIABLES = (SIZING_DONE, VARIABLE, 'DesignDaySum', 'DesignDayHours', 'DesignDayNumber')
#: The line of ``InitASTvariables``, which EnergyPlus runs at the beginning of each environment
INIT_LINE = f'set {SIZING_DONE} = 1'
#: The condition of the first timestep of a day: ``Minute`` is the end of the timestep, and ``ZoneTimeStep`` its length
#: in hours
FIRST_TIMESTEP = '(Hour == 0) && (Minute < ((60*ZoneTimeStep)+0.5))'
_INIT_PROGRAM = 'InitASTvariables'
#: The names of the outdoor units of the VRF systems of accim, one for each of their zones (accim.sim.hvac.vrf)
_OUTDOOR_UNIT_PREFIX = 'VRF OUTDOOR UNIT_'


def sized_with_the_design_days(idf) -> bool:
    """Whether EnergyPlus has to size the HVAC systems of a model with the mean outdoor temperature of its design days:
    True if it has the VRF systems of accim and the ``Sizing:Zone`` objects of all their zones calculate their cooling
    air flow with a temperature difference (``supply_air_temp_input_method='temperature difference'``).

    :param idf: The model (eppy).
    """
    zones = {name[len(_OUTDOOR_UNIT_PREFIX):] for name in (
        str(unit.fieldvalues[1]).strip().upper() for unit in idf.idfobjects['AirConditioner:VariableRefrigerantFlow'])
        if name.startswith(_OUTDOOR_UNIT_PREFIX)}
    methods = {str(sizing.Zone_or_ZoneList_Name).strip().upper():
               str(sizing.Zone_Cooling_Design_Supply_Air_Temperature_Input_Method).strip().upper()
               for sizing in idf.idfobjects['Sizing:Zone']}
    return bool(zones) and all(methods.get(zone) == 'TEMPERATUREDIFFERENCE' for zone in zones)


def program_lines(design_days: bool = True) -> List[str]:
    """The lines of the program ``SetDesignDayMean``.

    :param design_days: True to size the systems with the mean outdoor temperature of the design days, False with 0 °C
        (:func:`sized_with_the_design_days`).
    """
    if not design_days:
        # RMOT and PMOT are 0 without the program
        return [f'if {SIZING_DONE} == 1', INIT_LINE, 'else', f'set {VARIABLE} = 0', 'endif']
    return [f'if {SIZING_DONE} == 1', INIT_LINE, 'else',
            f'if {FIRST_TIMESTEP}',
            # The previous day, if it was a whole day of this design day (or of these days of the weather file)
            'if (DesignDayHours == 24) && (DesignDayNumber == CurrentEnvironment)',
            f'set {VARIABLE} = DesignDaySum/24',
            'else', f'set {VARIABLE} = OutT', 'endif',
            'set DesignDaySum = 0', 'set DesignDayHours = 0', 'set DesignDayNumber = CurrentEnvironment', 'endif',
            # The hourly values: those of the timesteps that end an hour
            'if Minute > 59.5', 'set DesignDaySum = DesignDaySum+OutT', 'set DesignDayHours = DesignDayHours+1',
            'endif',
            f'set RMOT = {VARIABLE}', f'set PMOT = {VARIABLE}', 'endif']


def add_design_day_mean(idf) -> None:
    """Add to a model with the ACCIS the EMS objects of this module that it does not have: the program
    ``SetDesignDayMean``, its program calling manager, before the other ones of its calling point, its global variables
    and the line of ``InitASTvariables``. The output IDFs of this version have them. The models made with accim 1.0 and
    1.1 get them with the programs of an outdoor metric (:func:`accim.sim.ems.outdoor_metric.set_outdoor_metric_code`),
    with those of the ACCIS (:func:`accim.sim.ems.programs.add_programs`) and in the studies with the parameter of the
    comfort standard or that of the outdoor metric (:mod:`accim.parametric_and_optimisation`).

    :param idf: The model (eppy), with the ACCIS of accim 1.0.0 or later.
    :raises ValueError: If the model has not the program ``InitASTvariables``.
    """
    init = idf.getobject('EnergyManagementSystem:Program', _INIT_PROGRAM)
    if init is None:
        raise ValueError(f'The model has not the EMS program {_INIT_PROGRAM} of the ACCIS.')
    lines = get_program_lines(init)
    if INIT_LINE not in lines:
        set_program_lines(init, [INIT_LINE] + lines)
    design_days = sized_with_the_design_days(idf)
    program = idf.getobject('EnergyManagementSystem:Program', PROGRAM)
    if program is None:
        add_program(idf, PROGRAM, program_lines(design_days))
    elif get_program_lines(program) == program_lines(not design_days):
        # The VRF systems of the model have changed since then
        set_program_lines(program, program_lines(design_days))
    managers = idf.idfobjects['EnergyManagementSystem:ProgramCallingManager']
    if PROGRAM.upper() not in {str(manager.Name).strip().upper() for manager in managers}:
        idf.newidfobject('EnergyManagementSystem:ProgramCallingManager', Name=PROGRAM,
                         EnergyPlus_Model_Calling_Point='BeginTimestepBeforePredictor', Program_Name_1=PROGRAM)
        managers = idf.idfobjects['EnergyManagementSystem:ProgramCallingManager']
        managers.insert(0, managers.pop(len(managers) - 1))
    declared = {str(name).strip().upper() for obj in idf.idfobjects['EnergyManagementSystem:GlobalVariable']
                for name in obj.fieldvalues[1:] if str(name).strip()}
    names = [name for name in VARIABLES if name.upper() not in declared]
    if names:
        idf.newidfobject('EnergyManagementSystem:GlobalVariable',
                         **{f'Erl_Variable_{number}_Name': name for number, name in enumerate(names, start=1)})
