# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The zones that a thermal comfort (Fanger) thermostat controls, in which two arguments of mixed mode of the ACCIS do
not act, so accim refuses them there (decided by the author on 2026-12-26; ``notes/decisions.md``).

``hvac_off_with_windows_open`` (:mod:`accim.sim.ems.hvac_off`) and the mode 'rule' of ``mixed_mode_control``
(:mod:`accim.sim.ems.mixed_mode_control`, called an option too below) act through the setpoint temperatures of a zone:
while its windows are open, the EMS gives -100 and 100 °C to the schedules of the heating and cooling setpoints of its
thermostat. A thermal comfort thermostat
(``ZoneControl:Thermostat:ThermalComfort``, whose setpoints are values of the PMV of Fanger) controls its zone
instead of the temperature thermostat while its control type schedule is not 0: the schedules get those values,
nothing follows them, and the HVAC system goes on heating and cooling with the windows open. Until 2026-12-26 only
:class:`accim.sim.accis.AddAccis` refused the options, and only with ``setpoint_type='pmv'``: a zone with such a
thermostat could get them in four other ways without a word, and check 2 of
:func:`accim.utils.verification.verify_accim_simulation` passed its setpoints.

Since then, the same ``ValueError``, before anything of the model changes:

- to give one of the options to a zone with a thermal comfort thermostat (:func:`check_options`):
  :func:`accim.sim.accis.modify_accis`; the modifiers of the parametric module (``modify_HVACoffVent`` and
  ``modify_MixedModeCtrl``, and :func:`check_parameters` when the parameters of a study are set); and
  :class:`accim.sim.accis.AddAccis`, for the zones that keep such a thermostat once the ACCIS is added (with the
  existing HVAC systems and ``existing_hvac_operative_temperature_control=True``, the default, the ACCIS removes those
  of the occupied zones, which then follow its setpoints, so the options work there);
- to give a thermal comfort thermostat to a zone of the ACCIS that has one of the options
  (:func:`check_thermostats`): the setpoints based on the PMV (:func:`accim.sim.pmv_index.apply_pmv_index_setpoints`,
  and the parametric module before it applies them to the models of a study), the VRF systems of accim with
  ``setpoint_type='pmv'`` (:func:`accim.sim.build.check_pmv_setpoints`; :class:`accim.sim.accis.AddAccis` leaves that
  IDF out with a warning that has the message, as the other models that the ACCIS cannot take) and
  :func:`accim.utils.editing.convert_standard_to_comfort_thermostats`.

What is refused is the request: a call that gives an option to a zone that has it already, with its thermal comfort
thermostat (a model written by hand, or by accim before that day), is refused too; one that takes the option away
(``hvac_off_with_windows_open=False``, or ``mixed_mode_control='default'``), or that does not name it, is not.

A zone has such a thermostat if a ``ZoneControl:Thermostat:ThermalComfort`` object names it, or a ZoneList with it.
One whose control type schedule is a ``Schedule:Constant`` object of 0 controls nothing at any time and is not
counted; with any other schedule it is, since it controls its zone whenever the schedule is not 0, and accim does not
read the values of the schedules. The zones of the ACCIS are found by the key of their EMS sensor ``<zone>_OpT``.
Only these functions look: the building blocks that they use (:func:`accim.sim.ems.hvac_off.set_hvac_off_input`,
:func:`accim.sim.ems.mixed_mode_control.set_mixed_mode_control_code`, :func:`accim.sim.build.add_accis_objects`...)
write what they are given.

The setpoints based on the PMV have a mixed mode of their own, with neither heating nor cooling while the windows
are open and with the same ``mixed_mode_control`` (:mod:`accim.sim.pmv_mixed_mode`), for the models without the ACCIS in
mixed mode.

The other arguments of the setpoints (the comfort standard, the category, their limits...) are not refused in those
zones, since the outputs of the ACCIS read them (the hours of comfort, for instance), but they change neither the
heating nor the cooling: :func:`accim.sim.accis.modify_accis` and the studies of the parametric module say it with a
warning since 2027-01-01 (:func:`warn_unused_setpoints`, :func:`warn_unused_parameters`).

The occupants of the zones with those thermostats cannot have the dynamic clothing model of ASHRAE 55 either, since
2026-12-29 (:func:`check_dynamic_clothing`): EnergyPlus stops before it simulates (tried with 9.4, 9.6, 25.2, 26.1 and
26.2).
"""

import numbers
import os
import warnings
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence

from accim._stack_level import find_stack_level

__all__ = [
    'OPTIONS',
    'PARAMETRIC_ADVICE',
    'THERMAL_COMFORT_THERMOSTAT',
    'WINDOW_ARGUMENTS',
    'check_dynamic_clothing',
    'check_options',
    'check_parameters',
    'check_thermostats',
    'control_type_schedule',
    'energyplus_zones',
    'gives_setpoints',
    'model_label',
    'thermal_comfort_thermostats',
    'warn_unused_parameters',
    'warn_unused_setpoints',
    'zones_with_dynamic_clothing',
    'zones_with_options',
    'zones_with_thermostats',
]

THERMAL_COMFORT_THERMOSTAT = 'ZoneControl:Thermostat:ThermalComfort'
#: The arguments of the two options, with the input of each one in the programs SetInputData_<zone>
OPTIONS = {'hvac_off_with_windows_open': 'HVACoffVent', 'mixed_mode_control': 'MixedModeCtrl'}
#: The arguments of modify_accis, and the parameters of a study, that only concern the windows: they act in a zone
#: whatever its thermostat follows
WINDOW_ARGUMENTS = ('ventilation_control', 'opening_factor_max_temp_diff', 'opening_factor_min_temp_diff',
                    'min_opening_factor', 'ventilation_setpoint_offset', 'min_outdoor_temp_offset', 'max_wind_speed')
#: The HVAC mode that acts through the setpoint temperatures: natural ventilation, which takes the heating and the
#: cooling away with them. Those of full air-conditioning and of mixed mode say what the windows do
_NATURAL_VENTILATION = 1

#: What the HVAC system of a zone would go on doing with its windows open
_STILL = 'heating and cooling'
#: How modify_accis takes each one away
_WITHOUT = {'hvac_off_with_windows_open': 'hvac_off_with_windows_open=False',
            'mixed_mode_control': "mixed_mode_control='default'"}
_OWN_MIXED_MODE = ('The setpoints based on the PMV have a mixed mode of their own, with neither heating nor cooling '
                   'while the windows are open, for the models without the ACCIS in mixed mode (mixed_mode=True and '
                   'mixed_mode_control of accim.sim.apmv.apply_pmv_setpoints and the others).')
#: What to do, in the message of :func:`check_options`: for the functions that give the options to the zones that
#: they are told, and for the parametric module, which writes them in all the zones ({it}: 'it' or 'them')
_ZONE_ADVICE = 'Give {it} only to the zones without those thermostats (zone_arguments of AddAccis and modify_accis).'
PARAMETRIC_ADVICE = ('The parametric module writes {it} in all the zones of a model, so this model cannot have {it} '
                     'as a parameter of a study.')
#: The names of Erl that are 1 (the options are on with ``set HVACoffVent = True`` too)
_ERL_ONES = ('TRUE', 'ON')


def _objects(idf, object_type: str) -> List[Any]:
    """The objects of a type, or none if the IDD of the model has not that type."""
    try:
        return list(idf.idfobjects[object_type])
    except KeyError:
        return []


def _shown(names: Sequence[str], most: int = 6) -> str:
    return f"{list(names)[:most]}{'...' if len(names) > most else ''}"


def model_label(idf) -> str:
    """The name of the file of a model, for the messages ('' if it was not read from a file)."""
    name = getattr(idf, 'idfname', None)
    return os.path.basename(str(name)) if isinstance(name, (str, os.PathLike)) and str(name) else ''


def control_type_schedule(thermostat) -> str:
    """The name of the control type schedule of a thermal comfort thermostat ('' if the object has none)."""
    name = getattr(thermostat, 'Thermal_Comfort_Control_Type_Schedule_Name', None)
    return '' if name is None else str(name).strip()


def _never_controls(idf, thermostat) -> bool:
    """Whether a thermal comfort thermostat controls nothing at any time: its control type schedule is a
    Schedule:Constant object of 0 (no thermal comfort control). The schedules of the other types are not read."""
    name = control_type_schedule(thermostat).upper()
    if not name:
        return False
    for schedule in _objects(idf, 'Schedule:Constant'):
        # The values of the object are [type, name, schedule type limits, hourly value]
        values = schedule.fieldvalues
        if str(values[1]).strip().upper() == name:
            try:
                return float(values[3]) == 0
            except (IndexError, TypeError, ValueError):
                return False
    return False


def thermal_comfort_thermostats(idf) -> Dict[str, List[str]]:
    """The thermal comfort thermostats (ZoneControl:Thermostat:ThermalComfort) of a model that can control their
    zones, by zone: the names of those of each zone that has one, by the name of the zone in capital letters. A
    thermostat of a ZoneList is one of each of its zones, and one whose control type schedule is a Schedule:Constant
    object of 0 is left out (it controls nothing at any time)."""
    thermostats = [thermostat for thermostat in _objects(idf, THERMAL_COMFORT_THERMOSTAT)
                   if not _never_controls(idf, thermostat)]
    if not thermostats:
        return {}
    # The values of a ZoneList object are [type, name, zone 1, zone 2...]
    zone_lists = {str(zone_list.fieldvalues[1]).strip().upper(): [str(name).strip().upper()
                                                                  for name in zone_list.fieldvalues[2:]
                                                                  if str(name).strip()]
                  for zone_list in _objects(idf, 'ZoneList')}
    found: Dict[str, List[str]] = {}
    for thermostat in thermostats:
        # The values of the object are [type, name, zone or ZoneList, ...]
        key = str(thermostat.fieldvalues[2]).strip().upper()
        for zone in zone_lists.get(key, [key]):
            found.setdefault(zone, []).append(str(thermostat.fieldvalues[1]))
    return found


def energyplus_zones(idf, zones: Iterable[str]) -> Dict[str, str]:
    """The EnergyPlus zone of some zones of the ACCIS, given by their names in the EMS objects: the key of the EMS
    sensor ``<zone>_OpT`` of each one (its operative temperature, which every model with the ACCIS has) or, without
    it, the zone of the target of that name (:func:`accim.sim.targets.resolve_targets`), or the name itself."""
    sensors = {str(sensor.Name).strip().upper(): str(sensor.OutputVariable_or_OutputMeter_Index_Key_Name).strip()
               for sensor in _objects(idf, 'EnergyManagementSystem:Sensor')}
    found, missing = {}, []
    for zone in zones:
        key = sensors.get(f'{zone}_OpT'.upper())
        if key:
            found[zone] = key
        else:
            missing.append(zone)
    if missing:
        try:
            from accim.sim.targets import resolve_targets

            targets = {target.ems_suffix: target.zone_name for target in resolve_targets(idf)}
        except (AttributeError, KeyError, TypeError, ValueError):
            # A model without the objects of its occupants: the names as they are
            targets = {}
        found.update({zone: targets.get(zone, zone) for zone in missing})
    return found


def zones_with_thermostats(idf, zones: Iterable[str],
                           zone_of: Optional[Mapping[str, str]] = None) -> Dict[str, List[str]]:
    """Those of some zones of the ACCIS (their names in the EMS objects) that have a thermal comfort thermostat that
    can control them (:func:`thermal_comfort_thermostats`), with the names of their thermostats.

    :param zone_of: The EnergyPlus zone of each of them, if known (:func:`energyplus_zones` otherwise).
    """
    thermostats = thermal_comfort_thermostats(idf)
    if not thermostats:
        return {}
    zones = list(zones)
    zone_of = energyplus_zones(idf, zones) if zone_of is None else zone_of
    return {zone: thermostats[str(zone_of.get(zone, zone)).strip().upper()] for zone in zones
            if str(zone_of.get(zone, zone)).strip().upper() in thermostats}


def check_options(idf, given: Mapping[str, Iterable[str]], where: str = '',
                  zone_of: Optional[Mapping[str, str]] = None, advice: Optional[str] = None) -> None:
    """Stop if a zone of the ACCIS that gets one of the options (see the module) has a thermal comfort thermostat.
    It reads the thermostats of the model only if a zone gets an option.

    :param idf: The model, as it is when the option would be written.
    :param given: The zones that get each option (their names in the EMS objects), by its argument (those of
        :data:`OPTIONS`).
    :param where: The name of the model, for the message (the input IDF of :class:`accim.sim.accis.AddAccis`, or
        the model of a study).
    :param zone_of: The EnergyPlus zone of each zone, if known (:func:`energyplus_zones` otherwise).
    :param advice: What to do, for the message, with ``{it}`` for the options; None for the functions that give them
        to the zones that they are told (:data:`PARAMETRIC_ADVICE` is that of the parametric module).
    :raises ValueError: If one of them has such a thermostat. The model is not changed.
    """
    refused: Dict[str, Dict[str, List[str]]] = {}
    for argument, zones in given.items():
        zones = list(zones)
        controlled = zones_with_thermostats(idf, zones, zone_of) if zones else {}
        if controlled:
            refused[argument] = controlled
    if not refused:
        return
    zones = list(dict.fromkeys(zone for controlled in refused.values() for zone in controlled))
    names = list(dict.fromkeys(name for controlled in refused.values() for found in controlled.values()
                               for name in found))
    it = 'them' if len(refused) > 1 else 'it'
    raise ValueError(
        f"{' and '.join(refused)} need{'' if len(refused) > 1 else 's'} the setpoint temperatures of the ACCIS in "
        f"control of the zones that get {it}: the zones {_shown(zones)}{f' of {where}' if where else ''} have thermal "
        f"comfort (Fanger) thermostats ({_shown(names)}), which control them with setpoints of the PMV and do not "
        f"follow those temperatures, so their HVAC systems would go on {_STILL} with the windows open. "
        f"{(_ZONE_ADVICE if advice is None else advice).format(it=it)} {_OWN_MIXED_MODE}")


def gives_setpoints(arguments: Mapping[str, Any]) -> bool:
    """Whether some of these arguments of modify_accis, or parameters of a study, change the setpoints of the ACCIS:
    none of :data:`WINDOW_ARGUMENTS` does, nor the options that are refused (:data:`OPTIONS`), nor an HVAC mode other
    than natural ventilation.

    :param arguments: Their values (one, or the list of those of a parameter); None for those that are not given.
    """
    def counts(name: str, value: Any) -> bool:
        if value is None or name in WINDOW_ARGUMENTS or name in OPTIONS:
            return False
        if name == 'hvac_mode':
            return _NATURAL_VENTILATION in (value if isinstance(value, (list, tuple)) else (value,))
        return True

    return any(counts(name, value) for name, value in arguments.items())


def warn_unused_setpoints(idf, zones: Iterable[str], what: str = 'this call', where: str = '') -> None:
    """Warn, once, of the zones of the ACCIS that get setpoints of it and do not follow them, since a thermal comfort
    thermostat controls them with setpoints of the PMV. Nothing said it until 2027-01-01: the model of
    ``setpoint_type='pmv'``, for instance, took a comfort standard from :func:`accim.sim.accis.modify_accis`, and its
    heating and its cooling were those of before.

    :param idf: The model.
    :param zones: The zones that get some argument of the setpoints (their names in the EMS objects).
    :param what: What gives it to them, for the message.
    :param where: The name of the model, for the message (one of the models of a study).
    """
    controlled = zones_with_thermostats(idf, zones)
    if not controlled:
        return
    names = list(dict.fromkeys(name for found in controlled.values() for name in found))
    warnings.warn(
        f"The zones {_shown(list(controlled))}{f' of {where}' if where else ''} have thermal comfort (Fanger) "
        f"thermostats ({_shown(names)}), which control them with setpoints of the PMV and do not follow the setpoint "
        f"temperatures of the ACCIS. What {what} gives to those setpoints is in the outputs of the ACCIS (the hours of "
        f"comfort, for instance), and changes neither the heating nor the cooling of these zones. To control them with "
        f"the setpoints of a comfort standard, add the ACCIS to the model without those thermostats, with "
        f"setpoint_type='temperature'.", UserWarning, stacklevel=find_stack_level())


def _is_on(value: Any) -> bool:
    """Whether the value of an input of a program is 1 for the EMS: the number, or a name of Erl that is 1."""
    if isinstance(value, numbers.Real):
        return value == 1
    return str(value).strip().upper() in _ERL_ONES


def zones_with_options(idf) -> Dict[str, List[str]]:
    """The zones of the ACCIS of a model (by their names in the EMS objects) that have each option in their inputs
    (the programs SetInputData_<zone>): ``HVACoffVent`` = 1 and ``MixedModeCtrl`` other than 0, by the argument of the
    option. The names of the inputs are read in any case, as the EMS reads them. The options that no zone has are left
    out (so it is empty for a model without them, or without the ACCIS)."""
    from accim.sim.ems.inputs import input_programs, read_inputs

    found: Dict[str, List[str]] = {}
    for zone, program in input_programs(idf).items():
        inputs = {str(name).upper(): value for name, value in read_inputs(program).items()}
        if _is_on(inputs.get(OPTIONS['hvac_off_with_windows_open'].upper(), 0)):
            found.setdefault('hvac_off_with_windows_open', []).append(zone)
        if inputs.get(OPTIONS['mixed_mode_control'].upper(), 0) != 0:
            found.setdefault('mixed_mode_control', []).append(zone)
    return found


def check_thermostats(idf, what: str, zones: Optional[Iterable[str]] = None, where: str = '') -> None:
    """Stop if a zone of the ACCIS that has one of the options (see the module) would get, or keep, a thermal comfort
    thermostat.

    :param idf: The model, before it gets the thermostats.
    :param what: What gives them, for the message ('the setpoints based on the PMV', for instance).
    :param zones: The EnergyPlus zones that get them, or that have them already (in any case); None for all the zones
        of the ACCIS.
    :param where: The name of the model, for the message (one of the models of a study).
    :raises ValueError: If one of those zones has an option. The model is not changed.
    """
    with_options = zones_with_options(idf)
    if not with_options:
        return
    wanted = None if zones is None else {str(zone).strip().upper() for zone in zones}
    zone_of = energyplus_zones(idf, {zone for names in with_options.values() for zone in names})
    found = {argument: [zone for zone in names
                        if wanted is None or str(zone_of.get(zone, zone)).strip().upper() in wanted]
             for argument, names in with_options.items()}
    found = {argument: names for argument, names in found.items() if names}
    if not found:
        return
    listed = ' and '.join(f'{argument} (the zones {_shown(names)})' for argument, names in found.items())
    raise ValueError(
        f"The model{f' {where}' if where else ''} has {listed} of the ACCIS, which act"
        f"{'' if len(found) > 1 else 's'} through its setpoint temperatures: the thermal comfort (Fanger) thermostats "
        f"of {what} control their zones with setpoints of the PMV and do not follow those temperatures, so their HVAC "
        f"systems would go on {_STILL} with the windows open. Take {' and '.join(found)} away first "
        f"(accim.sim.accis.modify_accis with {' and '.join(_WITHOUT[argument] for argument in found)}). "
        f"{_OWN_MIXED_MODE}")


def zones_with_dynamic_clothing(idf) -> List[str]:
    """The EnergyPlus zones with occupants whose clothing insulation is always that of the dynamic clothing model of
    ASHRAE 55: the Clothing Insulation Calculation Method of their People (or People:Instance) object is
    DynamicClothingModelASHRAE55, or CalculationMethodSchedule with a schedule that is always 2."""
    from accim.sim.people import get_people_objects, schedule_values
    from accim.sim.targets import resolve_targets

    def is_dynamic(people) -> bool:
        method = str(getattr(people, 'Clothing_Insulation_Calculation_Method', '') or '').strip().upper()
        if method != 'CALCULATIONMETHODSCHEDULE':
            return method == 'DYNAMICCLOTHINGMODELASHRAE55'
        name = str(people.Clothing_Insulation_Calculation_Method_Schedule_Name or '').strip()
        return bool(name) and schedule_values(idf, name) == {2.0}

    dynamic = {str(people.Name).strip().upper() for people in get_people_objects(idf) if is_dynamic(people)}
    if not dynamic:
        return []
    return list(dict.fromkeys(target.zone_name for target in resolve_targets(idf)
                              if dynamic & {str(name).strip().upper() for name in target.people_names}))


def check_dynamic_clothing(what: str, zones: Iterable[str], thermostats: Optional[Iterable[str]] = None) -> None:
    """Stop if the clothing insulation of the occupants of a zone with a thermal comfort thermostat would be that of
    the dynamic clothing model of ASHRAE 55 at all times. EnergyPlus stops then before it simulates ("Clothing
    Insulation schedule is not found"), although the People object has its schedule; with the method
    CalculationMethodSchedule and a schedule that is 1 in some period, it does not.

    :param what: What the thermostats are those of, for the message ('the setpoints based on the PMV', for instance).
    :param zones: The EnergyPlus zones whose occupants have, or would get, that clothing insulation
        (:func:`zones_with_dynamic_clothing`).
    :param thermostats: The zones that have, or would get, such a thermostat (in any case); None for all of them.
    :raises ValueError: If a zone is in both. The model is not changed.
    """
    wanted = None if thermostats is None else {str(zone).strip().upper() for zone in thermostats}
    found = [zone for zone in zones if wanted is None or str(zone).strip().upper() in wanted]
    if found:
        raise ValueError(
            f'EnergyPlus stops with the dynamic clothing model of ASHRAE 55 (the method DynamicClothingModelASHRAE55 '
            f'of the People objects) in the zones with thermal comfort (Fanger) thermostats, as those of {what}: the '
            f'zones {_shown(found)}. Give their occupants a clothing insulation schedule: a number, a value for each '
            f'season or a function of an outdoor temperature (clothing_insulation of '
            f'accim.sim.apmv.set_pmv_input_parameters).')


def check_parameters(buildings: Iterable[Any], parameters: Mapping[str, Any]) -> None:
    """Look at the parameters of a study of the parametric module when they are set, so that an option that a model
    cannot take is found then and not in the first simulation that writes it: ``hvac_off_with_windows_open`` and
    ``mixed_mode_control`` with a value other than 0 among their options (or in their range), in a model whose zones
    of the ACCIS have thermal comfort thermostats. Their modifiers write them in all the zones.

    :param buildings: The models of the study (what is not a model is left out: a study can be planned without
        them).
    :param parameters: Its parameters of accim, ``{name: options or range}``.
    :raises ValueError: As :func:`check_options`.
    """
    from accim.sim.ems.inputs import input_programs

    def gives(name: str) -> bool:
        if name not in parameters:
            return False
        values = parameters[name]
        values = list(values) if isinstance(values, (list, tuple)) else [values]
        return any(isinstance(value, (bool, numbers.Real)) and value != 0 for value in values)

    given = [name for name in OPTIONS if gives(name)]
    if not given:
        return
    models = [building for building in buildings if hasattr(building, 'idfobjects')]
    for position, building in enumerate(models, 1):
        zones = list(input_programs(building))
        where = model_label(building) or (f'the model {position} of the {len(models)}' if len(models) > 1 else '')
        check_options(building, {name: zones for name in given}, where=where, advice=PARAMETRIC_ADVICE)


def warn_unused_parameters(buildings: Iterable[Any], parameters: Mapping[str, Any]) -> None:
    """The same as :func:`warn_unused_setpoints` for a study of the parametric module, when its parameters are set: the
    models that keep the ACCIS that they had (``bypass_add_accis=True``) can have those thermostats in its zones, and
    all the simulations of a parameter of the setpoints would use the same heating and cooling.

    :param buildings: The models of the study (what is not a model is left out).
    :param parameters: Its parameters of accim, ``{name: options or range}``.
    """
    from accim.sim.ems.inputs import input_programs

    if not gives_setpoints(parameters):
        return
    for building in buildings:
        if hasattr(building, 'idfobjects'):
            warn_unused_setpoints(building, list(input_programs(building)), 'a study', model_label(building))
