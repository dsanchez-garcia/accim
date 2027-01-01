# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""Schedules of the HVAC systems: those that accim adds to the thermostats and the availability of the VRF systems
and of the existing HVAC systems, and the values of the schedules of a model.

The schedules of all the types (:data:`SCHEDULE_TYPES`) share their names in EnergyPlus, which stops with two of the
same name ("duplicate name") and does not tell capitals apart. So accim looks for a name in all of them before it adds a
schedule (:func:`find_schedule`, since 2026-12-31; before, only in those of the type that it adds), and uses the one
that the model has: as it is, with a warning if its values are not those that accim needs (:func:`give_schedule`), or
with an EMS actuator of its type if the EMS sets it."""

import warnings
from typing import Any, Dict, Iterable, Optional, Set, Tuple

from accim._stack_level import find_stack_level
from accim.sim.hvac.thermostats import objects
from accim.sim.model import AccimModel

__all__ = [
    'ALWAYS_ON_SCHEDULE',
    'DESIGN_DAY_SCHEDULE',
    'DUAL_SETPOINT_CONTROL_SCHEDULE',
    'RADIATIVE_FRACTION_SCHEDULE',
    'SCHEDULE_TYPES',
    'add_compact_schedule',
    'add_design_day_schedule',
    'add_radiative_fraction_schedule',
    'find_schedule',
    'give_schedule',
    'has_schedule',
    'is_always_on',
    'schedule_values',
]

#: The schedule that is always 1 (the availability of the VRF systems, by default).
ALWAYS_ON_SCHEDULE = 'On 24/7'
#: The control type schedule of the thermostats that always use their ThermostatSetpoint:DualSetpoint object (4).
DUAL_SETPOINT_CONTROL_SCHEDULE = 'Control type schedule: Always 4'
#: The radiative fraction of the operative temperature that the thermostats control: 0.5, as in the output 'Zone
#: Operative Temperature', but 0 (the air temperature) on the design days, so that the sizing calculations size the
#: HVAC systems for the air temperature, as without operative temperature control.
RADIATIVE_FRACTION_SCHEDULE = 'TypOperativeTempControlSch'
#: The schedule that is 1 on the design days (the day types SummerDesignDay and WinterDesignDay) and 0 on the other
#: days, which the EMS of mixed mode, and that of the windows of full air-conditioning on the design days, read (sensor
#: DesignDay).
DESIGN_DAY_SCHEDULE = 'ACCIS Design Days'

#: The types of the schedules that other objects refer to, which share their names in EnergyPlus (those of the reference
#: ScheduleNames of its IDD, from 9.4 to 26.2; Schedule:Year:Rules is of 26.2)
SCHEDULE_TYPES = ('Schedule:Year', 'Schedule:Compact', 'Schedule:Constant', 'Schedule:File', 'Schedule:Year:Rules',
                  'ExternalInterface:Schedule', 'ExternalInterface:FunctionalMockupUnitImport:To:Schedule',
                  'ExternalInterface:FunctionalMockupUnitExport:To:Schedule')
_DESIGN_DAYS = {'SUMMERDESIGNDAY', 'WINTERDESIGNDAY'}


def find_schedule(idf, name: str) -> Tuple[Optional[str], Any]:
    """The type and the object of the schedule of a model with a name, of any type (:data:`SCHEDULE_TYPES`) and in any
    case, as EnergyPlus looks for it; (None, None) if the model has none.

    The type is that of the EMS actuators that set the value of the schedule."""
    key = str(name).strip().upper()
    for object_type in SCHEDULE_TYPES:
        for schedule in objects(idf, object_type):
            # (the field is 'Schedule Name' in ExternalInterface:FunctionalMockupUnitExport:To:Schedule)
            own = getattr(schedule, 'Name', None) or getattr(schedule, 'Schedule_Name', '')
            if str(own).strip().upper() == key:
                return object_type, schedule
    return None, None


def give_schedule(idf, name: str, *fields: str, type_limits: str = 'Any Number', any_values: bool = False) -> bool:
    """Give a model a Schedule:Compact object with its fields, unless it has a schedule with that name, of any type and
    in any case (:func:`find_schedule`): that one stays, and what accim adds uses it as it is. If its values on the days
    of the run periods are not those of the fields, or accim cannot read them (:func:`schedule_values`), a warning says
    it.

    :param any_values: True for no warning: the EMS sets the values of the schedule, or no object of accim uses it.
    :return: True if the model did not have it.
    """
    object_type, _ = find_schedule(idf, name)
    if object_type is None:
        idf.newidfobject('Schedule:Compact', Name=name, Schedule_Type_Limits_Name=type_limits,
                         **{f'Field_{n}': value for n, value in enumerate(fields, start=1)})
        return True
    needed = _compact_values(fields)
    values = needed if any_values else schedule_values(idf, name)
    if values != needed:
        found = ('has values that accim cannot read' if values is None else
                 f'takes the values {_listed_values(values)} on the days of the run periods')
        warnings.warn(f'The schedule {name!r} of the model ({object_type}) {found}, and accim needs one with that name '
                      f'that is always {_listed_values(needed)}. EnergyPlus stops with two schedules of the same name, '
                      f'so accim uses that of the model, and the HVAC systems, thermostats, windows or occupants that '
                      f'follow it do not work as accim says. Rename it, in the model and in all its objects that use '
                      f'it, for accim to add its own.', UserWarning, stacklevel=find_stack_level())
    return False


def _listed_values(values: Set[float]) -> str:
    numbers = [f'{value:g}' for value in sorted(values)]
    return ', '.join(numbers[:4]) + (f'... {numbers[-1]}' if len(numbers) > 4 else '')


def add_compact_schedule(model: AccimModel, name: str, *fields: str, type_limits: str = 'Any Number',
                         any_values: bool = False) -> None:
    """Add a Schedule:Compact object with its fields, unless the model has a schedule with that name, of any type
    (:func:`give_schedule`)."""
    added = give_schedule(model.idf, name, *fields, type_limits=type_limits, any_values=any_values)
    model.log(f'{name} Schedule has been added' if added else f'{name} Schedule already was in the model')


def add_radiative_fraction_schedule(model: AccimModel) -> None:
    """Add the schedule of the radiative fraction of the operative temperature thermostats
    (:data:`RADIATIVE_FRACTION_SCHEDULE`) if the model does not have it."""
    add_compact_schedule(model, RADIATIVE_FRACTION_SCHEDULE, 'Through: 12/31',
                         'For: SummerDesignDay WinterDesignDay', 'Until: 24:00,0', 'For: AllOtherDays',
                         'Until: 24:00, 0.5', type_limits='Temperature')


def add_design_day_schedule(model: AccimModel) -> None:
    """Add the schedule of the design days (:data:`DESIGN_DAY_SCHEDULE`) if the model does not have it."""
    add_compact_schedule(model, DESIGN_DAY_SCHEDULE, 'Through: 12/31', 'For: SummerDesignDay WinterDesignDay',
                         'Until: 24:00,1', 'For: AllOtherDays', 'Until: 24:00,0')


def _schedules(idf, types: Iterable[str]) -> Dict[str, object]:
    return {str(obj.Name).strip().upper(): obj for object_type in types for obj in objects(idf, object_type)}


def has_schedule(idf, name: str) -> bool:
    """Whether the model has a schedule with a name, of any type (in any case)."""
    return find_schedule(idf, name)[1] is not None


def _number(value) -> Optional[float]:
    try:
        return float(str(value).strip())
    except ValueError:
        return None


def _day_values(idf, names: Iterable[str]) -> Optional[Set[float]]:
    days = _schedules(idf, ('Schedule:Day:Hourly', 'Schedule:Day:Interval', 'Schedule:Day:List'))
    values: Set[float] = set()
    for name in names:
        day = days.get(str(name).strip().upper())
        if day is None:
            return None
        # The values of the fields are [type, name, type limits, ...]
        kind = day.key.upper()
        if kind == 'SCHEDULE:DAY:HOURLY':
            fields = day.fieldvalues[3:]
        elif kind == 'SCHEDULE:DAY:INTERVAL':
            fields = day.fieldvalues[5::2]
        else:
            fields = day.fieldvalues[5:]
        numbers = [_number(f) for f in fields if str(f).strip() != '']
        if None in numbers:
            return None
        values.update(numbers)
    return values


def _week_day_names(idf, names: Iterable[str]) -> Optional[Set[str]]:
    """The day schedules of the run periods (not those of the design days) of some week schedules."""
    weeks = _schedules(idf, ('Schedule:Week:Daily', 'Schedule:Week:Compact'))
    days: Set[str] = set()
    for name in names:
        week = weeks.get(str(name).strip().upper())
        if week is None:
            return None
        values = week.fieldvalues
        if week.key.upper() == 'SCHEDULE:WEEK:DAILY':
            # Sunday to Saturday and Holiday, and the custom days, which special days can use (not the design days)
            days.update(str(d) for d in values[2:10] + values[12:14] if str(d).strip())
            continue
        for day_types, day in zip(values[2::2], values[3::2]):
            types = str(day_types).upper().replace('FOR:', '').split()
            if not set(types) <= _DESIGN_DAYS:
                days.add(str(day))
    return days


def _compact_values(fields) -> Optional[Set[float]]:
    values: Set[float] = set()
    design_days = False
    # accim writes some pairs of fields in one ('Until: 24:00,1')
    for token in (t.strip() for field in fields for t in str(field).split(',')):
        upper = token.upper()
        if not token or upper.startswith(('THROUGH:', 'UNTIL:', 'INTERPOLATE:')):
            continue
        if upper.startswith('FOR:'):
            design_days = set(upper[len('FOR:'):].split()) <= _DESIGN_DAYS
            continue
        number = _number(token)
        if number is None:
            return None
        if not design_days:
            values.add(number)
    return values


def schedule_values(idf, name: str) -> Optional[Set[float]]:
    """The values that a schedule takes on the days of the run periods (those of the design days are left out).

    :param idf: The eppy or besos IDF object.
    :param name: The name of a Schedule:Constant, Schedule:Compact or Schedule:Year object (in any case).
    :return: The set of values, or None if accim cannot read them: a schedule of another type (a Schedule:File, for
        instance), one that is not in the model, or one with values that are not numbers.
    """
    object_type, schedule = find_schedule(idf, name)
    if schedule is None:
        return None
    # The values of the fields are [type, name, type limits, ...]
    kind, values = object_type.upper(), schedule.fieldvalues
    if kind == 'SCHEDULE:CONSTANT':
        value = _number(values[3]) if len(values) > 3 else 0.0
        return None if value is None else {value}
    if kind == 'SCHEDULE:COMPACT':
        return _compact_values(values[3:])
    if kind == 'SCHEDULE:YEAR':
        days = _week_day_names(idf, [w for w in values[3::5] if str(w).strip()])
        return None if days is None else _day_values(idf, days)
    return None


def is_always_on(idf, name: str) -> Optional[bool]:
    """Whether a schedule is above 0 on all the days of the run periods (an availability schedule that never
    switches off).

    :param idf: The eppy or besos IDF object.
    :param name: The name of the schedule; a blank name (no schedule) is always on, as in EnergyPlus.
    :return: True or False, or None if accim cannot read the values of the schedule (see :func:`schedule_values`).
    """
    if not str(name).strip():
        return True
    values = schedule_values(idf, name)
    if values is None:
        return None
    return all(value > 0 for value in values)
