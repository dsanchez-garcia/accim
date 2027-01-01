# accim - Adaptive-Comfort-Control-Implemented Model
# Copyright (C) 2021-2026 Daniel Sánchez-García
# Distributed under the GNU General Public License v3 or later.

"""The steps that add the ACCIS to a model, shared by :class:`accim.sim.accis.AddAccis` (files) and
:func:`accim.sim.accis.add_accis_to_idf` (IDF objects)."""

import warnings
from typing import Callable, Iterable, Optional

import pandas as pd

from accim._stack_level import find_stack_level
from accim.sim import outputs
from accim.sim.ems import objects as ems_objects
from accim.sim.ems.design_days import close_windows_on_design_days
from accim.sim.ems.programs import add_program_calling_managers, add_programs
from accim.sim.hvac import existing, vrf
from accim.sim.hvac.zone_systems import check_loops
from accim.sim.model import AccimModel
from accim.sim.people import set_comfort_models

__all__ = ['add_accis_objects', 'add_outputs', 'check_pmv_setpoints']


def check_pmv_setpoints(idf, script_type: str, setpoint_type: str) -> None:
    """Stop if the ACCIS, or the VRF systems of accim, cannot take a model that has the setpoints based on the PMV of
    :mod:`accim.sim.apmv` (the EMS programs ``apply_<index>_<zone>`` and ``set_zone_input_data_<zone>`` of a zone).
    :class:`accim.sim.accis.AddAccis`, :func:`accim.sim.accis.add_accis_to_idf` and
    :func:`accim.sim.apmv.add_vrf_system` call it before they scan the model, which already changes it in mixed mode.

    - With setpoint temperatures (``setpoint_type='temperature'``): the thermal comfort thermostats of those setpoints
      would keep the control of the zones, so the setpoint temperatures of the ACCIS would control nothing; and the
      People objects would lose the Fanger model (:func:`accim.sim.people.set_comfort_models`), whose PMV those
      programs read, so EnergyPlus stopped ("Invalid Output:Variable or Output:Meter Name = ZONE THERMAL COMFORT
      FANGER MODEL PMV") without a word of accim until 2026-12-24.
    - With ``setpoint_type='pmv'``: the VRF systems of accim give each occupied zone the thermal comfort thermostat
      ``<zone> Comfort Control`` (:func:`accim.sim.hvac.vrf.set_pmv_setpoints`), unless it is there, in place of those
      that the model has. If the setpoints were applied to the model without them, their thermostats have other names,
      and the setpoints would control nothing without them. With those of the VRF systems (the setpoints applied after
      ``add_vrf_system()``, or after the ACCIS), the model is taken, and stays as it was for those setpoints.
    - In mixed mode (``script_type`` 'vrf_mm'), if those setpoints have their own mixed mode
      (:mod:`accim.sim.pmv_mixed_mode`, the EMS programs ``apply_mixed_mode_<zone>``): both would open and close the
      windows, and the last program of each timestep would win. In the other order, that mixed mode on a model with the
      ACCIS in mixed mode, it was an error already; in this one, until 2026-12-26, only the warning of the other EMS
      actuators of the windows said it.

    Without those setpoints, the VRF systems replace the thermal comfort thermostats that the model has, as its other
    thermostats, with a warning (:func:`accim.sim.hvac.vrf.remove_comfort_thermostats`): a model of
    ``add_vrf_system()``, or of the ACCIS with ``setpoint_type='pmv'``, can be given to the ACCIS with setpoint
    temperatures (since 2026-12-26; until then they stayed, and kept the control of their zones).

    And, since 2026-12-26 (decided by the author that day), it stops with ``setpoint_type='pmv'`` if a zone of the
    model has ``hvac_off_with_windows_open``, or ``mixed_mode_control='rule'``, of the ACCIS, which act through its
    setpoint temperatures: the thermal comfort thermostats that the VRF systems give to the zones do not follow them
    (:func:`accim.sim.ems.thermal_comfort_zones.check_thermostats`).

    And, since that day too, it stops with the VRF systems if a DemandManager:Thermostats object of the model names a
    thermostat that they replace, with which EnergyPlus would stop
    (:func:`accim.sim.hvac.vrf.check_replaced_thermostats`).

    And, since 2026-12-28 (decided by the author that day), it stops with the VRF systems if the model has loops of air
    or of water that serve its zones, which they would leave cut (:func:`accim.sim.hvac.zone_systems.check_loops`).

    And, since 2026-12-29, it stops with ``setpoint_type='pmv'`` if the occupants of a zone have the dynamic clothing
    model of ASHRAE 55, with which EnergyPlus would stop
    (:func:`accim.sim.ems.thermal_comfort_zones.check_dynamic_clothing`).

    And, before all that, if the model has the changeover from the cooling to the windows of a development version of
    accim (:func:`accim.sim.ems.mixed_mode_control.check_no_changeover`).

    :raises ValueError: In the eight cases above.
    """
    from accim.sim.ems.mixed_mode_control import check_no_changeover
    from accim.sim.hvac.thermostats import is_own_comfort_thermostat
    from accim.sim.pmv_index import PMV_INDICES
    from accim.sim.pmv_mixed_mode import PROGRAM_PREFIX as MIXED_MODE_PREFIX

    check_no_changeover(idf)
    if script_type.startswith('vrf'):
        check_loops(idf)
        vrf.check_replaced_thermostats(idf)
    if setpoint_type == 'pmv':
        from accim.sim.ems.thermal_comfort_zones import (
            check_dynamic_clothing,
            check_thermostats,
            zones_with_dynamic_clothing,
        )

        systems = "the VRF systems of accim with setpoint_type='pmv' (those of accim.sim.apmv.add_vrf_system too)"
        check_thermostats(idf, systems)
        check_dynamic_clothing(systems, zones_with_dynamic_clothing(idf))

    names = {str(program.Name).strip().upper(): str(program.Name)
             for program in idf.idfobjects['EnergyManagementSystem:Program']}
    prefixes = [f'APPLY_{index.name}_'.upper() for index in PMV_INDICES.values()]
    programs = [name for key, name in names.items() for prefix in prefixes
                if key.startswith(prefix) and f'SET_ZONE_INPUT_DATA_{key[len(prefix):]}' in names]
    if not programs:
        return
    shown = f"{programs[:4]}{'...' if len(programs) > 4 else ''}"
    if setpoint_type != 'pmv':
        raise ValueError(f"The model has the setpoints based on the PMV of accim.sim.apmv (the EMS programs {shown}), "
                         f"whose thermal comfort (Fanger) thermostats control its zones: with "
                         f"setpoint_type='temperature', the setpoint temperatures of the ACCIS would control "
                         f"nothing, and the People objects would lose the Fanger model that those programs read. Add "
                         f"the ACCIS to the model before those setpoints (they can be applied to a model of the "
                         f"ACCIS), or to the model without them.")
    other = [str(t.Name) for t in idf.idfobjects['ZoneControl:Thermostat:ThermalComfort']
             if not is_own_comfort_thermostat(idf, t)]
    if other:
        raise ValueError(f"The model has the setpoints based on the PMV of accim.sim.apmv (the EMS programs {shown}) "
                         f"with thermal comfort thermostats that are not those of the VRF systems of accim "
                         f"({other[:4]}{'...' if len(other) > 4 else ''}): the VRF systems would replace them with "
                         f"theirs, and those setpoints would control nothing. Add the VRF systems (the ACCIS, or "
                         f"accim.sim.apmv.add_vrf_system) to the model before those setpoints.")
    mixed_mode = [name for key, name in names.items() if key.startswith(MIXED_MODE_PREFIX.upper())]
    if mixed_mode and script_type.endswith('_mm'):
        raise ValueError(f"The model has the mixed mode of the setpoints based on the PMV of accim.sim.apmv (the EMS "
                         f"programs {mixed_mode[:4]}{'...' if len(mixed_mode) > 4 else ''}), which opens and closes "
                         f"its windows: the ACCIS in mixed mode (script_type={script_type!r}) would give them another "
                         f"opening. Add the ACCIS in full air-conditioning (script_type 'vrf_ac'), with which that "
                         f"mixed mode stays as it is, or add it to the model without those setpoints.")


def add_accis_objects(
    model: AccimModel,
    supply_air_temp_input_method: Optional[str] = None,
    vrf_availability_schedule: str = 'On 24/7',
    vrf_eer: float = 2,
    vrf_cop: float = 2.1,
    add_building_averages: bool = False,
    debug_ems: bool = False,
    existing_hvac_operative_temperature_control: bool = True,
    existing_hvac_availability_schedule: Optional[str] = None,
    existing_hvac_widen_outdoor_temperature_limits: bool = False,
    existing_hvac_ideal_loads_backup: bool = False,
    existing_hvac_radiant_setpoints: bool = True,
) -> None:
    """Add the HVAC systems (VRF) or adapt the existing ones, and add the EMS objects of the ACCIS. The windows and
    doors that keep the control of the model (all of them in full air-conditioning, and those of the zones without
    occupants in mixed mode) are closed on the design days, those of the zones whose HVAC systems EnergyPlus sizes
    (:func:`accim.sim.ems.design_days.close_windows_on_design_days`).

    :param model: The model, already scanned.
    :param supply_air_temp_input_method: 'supply air temperature' or 'temperature difference' (VRF only).
    :param vrf_availability_schedule: The availability schedule of the VRF systems.
    :param vrf_eer: The energy efficiency ratio of the VRF systems.
    :param vrf_cop: The coefficient of performance of the VRF systems.
    :param add_building_averages: True to add the building averages of the hours of each zone and some outputs.
    :param debug_ems: True to make EnergyPlus write the EDD file of the EMS.
    :param existing_hvac_operative_temperature_control: With the existing HVAC systems and temperature setpoints,
        True to make the thermostat of each occupied zone control the operative temperature between the setpoints of
        the zone at all times (:func:`accim.sim.hvac.existing.set_operative_temperature_thermostats`); False to keep
        the thermostats of the model, which control the air temperature, as in accim 0.x.
    :param existing_hvac_availability_schedule: With the existing HVAC systems, the name of the schedule that makes
        them available (:func:`accim.sim.hvac.existing.make_available`), or None to keep their availability (with a
        warning if it can switch them off).
    :param existing_hvac_widen_outdoor_temperature_limits: With the existing HVAC systems, True to widen their outdoor
        temperature limits to those of the VRF systems of accim
        (:func:`accim.sim.hvac.existing.widen_outdoor_temperature_limits`); False to keep them (with a warning if
        they are narrower).
    :param existing_hvac_ideal_loads_backup: With the existing HVAC systems, True to add to each occupied zone a
        backup ideal loads air system that supplies the load that they do not meet
        (:func:`accim.sim.hvac.existing.add_ideal_loads_backups`).
    :param existing_hvac_radiant_setpoints: With the existing HVAC systems and temperature setpoints, True to make
        their radiant systems, ventilated slabs and cooling panels follow the setpoints of their zones with the
        operative temperature (:func:`accim.sim.hvac.existing.set_radiant_setpoints`); False to keep them as in the
        model (with a warning).
    """
    set_comfort_models(model)
    if model.script_type.startswith('vrf'):
        vrf.add_vrf_system(model, supply_air_temp_input_method, vrf_eer=vrf_eer, vrf_cop=vrf_cop,
                           vrf_availability_schedule=vrf_availability_schedule)
        if model.script_type == 'vrf_mm':
            vrf.check_ventilation(model)
        vrf.add_setpoint_schedules(model)
    else:
        # The radiant systems first, so that the zones whose radiant systems follow the setpoints do not get the
        # warning of the zones without a thermostat
        if existing_hvac_radiant_setpoints and model.setpoint_type == 'temperature':
            existing.set_radiant_setpoints(model)
        else:
            existing.warn_own_setpoints(model)
        if existing_hvac_operative_temperature_control and model.setpoint_type == 'temperature':
            existing.set_operative_temperature_thermostats(model)
        else:
            already = existing.earlier_operative_temperature_warning(model)
            existing.add_setpoint_schedules(model)
            for message in (already, existing.own_thermal_comfort_warning(model)):
                if message is not None and model.setpoint_type == 'temperature':
                    warnings.warn(message, stacklevel=find_stack_level())
        if existing_hvac_availability_schedule is None:
            existing.warn_availability(model)
        else:
            existing.make_available(model, existing_hvac_availability_schedule)
        if existing_hvac_widen_outdoor_temperature_limits:
            existing.widen_outdoor_temperature_limits(model)
        else:
            existing.warn_outdoor_temperature_limits(model)
        if existing_hvac_ideal_loads_backup:
            existing.add_ideal_loads_backups(model)

    add_programs(model)
    ems_objects.add_output_variables(model)
    ems_objects.add_global_variables(model)
    ems_objects.add_internal_variables(model)
    ems_objects.add_sensors(model)
    ems_objects.add_actuators(model)
    if model.script_type.startswith('vrf'):
        vrf.add_coil_sensors(model)
    elif model.script_type == 'ex_mm':
        existing.add_load_sensors(model)
    if model.is_mixed_mode:
        ems_objects.add_design_day_sensor(model)
    add_program_calling_managers(model)
    # In full air-conditioning, the windows of the model keep its control, but are closed on the design days; in mixed
    # mode with the existing HVAC systems, also those of the zones with thermostats that it does not take
    close_windows_on_design_days(model)
    if add_building_averages:
        ems_objects.add_building_averages(model)

    outputs.add_output_control_files(model)
    outputs.add_variable_dictionary(model)
    if debug_ems:
        outputs.add_ems_debug_output(model)


def add_outputs(
    model: AccimModel,
    output_type: str,
    output_frequencies: Iterable[str],
    keep_existing_outputs: bool,
    outputs_dataframe: Optional[pd.DataFrame] = None,
    file: Optional[str] = None,
    ask: Optional[Callable[[str], str]] = None,
) -> None:
    """Add the Output:Variable objects of an output type, or those of a DataFrame.

    :param model: The model, with the ACCIS.
    :param output_type: 'simplified', 'standard', 'detailed' or 'custom' (detailed, and then ask which to keep).
    :param output_frequencies: The reporting frequencies.
    :param keep_existing_outputs: False to remove the existing outputs first.
    :param outputs_dataframe: If given, the outputs are replaced with its rows (those of ``file``, if given).
    :param file: The name of the model in the 'file' column of ``outputs_dataframe``.
    :param ask: The function that asks the outputs to keep with output type 'custom' (by default, ``input``).
    """
    if not keep_existing_outputs:
        outputs.remove_existing_outputs(model)
    output_type = output_type.lower()
    if output_type == 'simplified':
        outputs.add_simplified_outputs(model, output_frequencies)
    else:
        outputs.add_standard_outputs(model, output_frequencies)
        if output_type in ('detailed', 'custom'):
            outputs.add_detailed_outputs(model, output_frequencies)
        if output_type == 'custom':
            outputs.select_custom_outputs(model, ask)
    if outputs_dataframe is not None:
        outputs.take_output_dataframe(model, outputs_dataframe, file)
    outputs.remove_duplicated_outputs(model)
